"""约十几秒的小文件演示；所有端口自动分配，不必手动开三个终端。"""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path

from channel import Link
from experiment import make_file, run_case
from summarize import summarize

KIND_NAMES = {1: "START", 2: "DATA", 3: "ACK", 4: "FIN"}
DIR_NAMES = {"f": "数据方向", "b": "ACK方向"}


def _read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            events.append(json.loads(line))
    return events


def format_retransmission_evidence(reliable_dir):
    reliable_dir = Path(reliable_dir)
    sender_events = _read_jsonl(reliable_dir / "sender.jsonl")
    channel_events = _read_jsonl(reliable_dir / "channel.jsonl")
    receiver_events = _read_jsonl(reliable_dir / "receiver.jsonl")

    timeout_blocks = []
    for event in sender_events:
        if event.get("event") == "timeout":
            block = event.get("block")
            if block not in timeout_blocks:
                timeout_blocks.append(block)
    if not timeout_blocks:
        return "本次演示未发生超时重传。"

    dup_blocks = {e.get("block") for e in receiver_events if e.get("event") == "duplicate"}
    target_block = next((b for b in timeout_blocks if b in dup_blocks), timeout_blocks[0])

    timeline = []
    for event in sender_events:
        if event.get("block") == target_block and event.get("event") in (
            "send", "timeout", "ack", "invalid_ack", "stale_ack"
        ):
            timeline.append((event["time"], 0, "sender", event))
    for event in channel_events:
        if event.get("block") == target_block and event.get("event") in ("drop", "corrupt"):
            timeline.append((event["time"], 1, "channel", event))
    for event in receiver_events:
        if event.get("block") == target_block and event.get("event") in ("write", "duplicate", "reject"):
            timeline.append((event["time"], 2, "receiver", event))

    timeline.sort(key=lambda item: (item[0], item[1]))
    t0 = timeline[0][0]
    lines = []
    send_count = 0
    write_count = 0
    dup_count = 0
    for ts, _, _, event in timeline:
        rel_ms = (ts - t0) * 1000.0
        kind = event.get("event")
        b = event.get("block")
        if kind == "send":
            send_count += 1
            kind_name = KIND_NAMES.get(event.get("kind"), str(event.get("kind")))
            lines.append(
                f"  +{rel_ms:6.1f} ms  [发送端] 发送块 {b} ({kind_name}, attempt={event.get('attempt', 0)}, {event.get('bytes', 0)}B)"
            )
        elif kind == "drop":
            dir_name = DIR_NAMES.get(event.get("direction"), str(event.get("direction")))
            lines.append(f"  +{rel_ms:6.1f} ms  [代理]   丢弃{dir_name}报文块 {b}")
        elif kind == "corrupt":
            dir_name = DIR_NAMES.get(event.get("direction"), str(event.get("direction")))
            lines.append(f"  +{rel_ms:6.1f} ms  [代理]   损坏{dir_name}报文块 {b}")
        elif kind == "timeout":
            rto_ms = float(event.get("rto", 0.0)) * 1000.0
            lines.append(f"  +{rel_ms:6.1f} ms  [发送端] 等待块 {b} 超时 (RTO={rto_ms:.0f}ms)，准备重传")
        elif kind == "write":
            write_count += 1
            lines.append(
                f"  +{rel_ms:6.1f} ms  [接收端] 首次收到块 {b}，写入临时文件 ({event.get('bytes', 0)}B)"
            )
        elif kind == "duplicate":
            dup_count += 1
            lines.append(f"  +{rel_ms:6.1f} ms  [接收端] 收到重复块 {b}，仅补发 ACK（不重复写盘）")
        elif kind == "reject":
            lines.append(f"  +{rel_ms:6.1f} ms  [接收端] 拒绝异常报文块 {b} ({event.get('reason', 'unknown')})")
        elif kind == "ack":
            attempt = event.get("attempt", 0)
            rtt = event.get("rtt")
            if attempt > 0 and rtt is None:
                karn_note = "，按 Karn 规则 rtt=null"
            elif rtt is not None:
                karn_note = f"，RTT={float(rtt) * 1000.0:.2f}ms"
            else:
                karn_note = ""
            lines.append(f"  +{rel_ms:6.1f} ms  [发送端] 收到有效 ACK({b}) (attempt={attempt}{karn_note})")
        elif kind == "invalid_ack":
            lines.append(f"  +{rel_ms:6.1f} ms  [发送端] 丢弃损坏/无效 ACK({b})")
        elif kind == "stale_ack":
            lines.append(f"  +{rel_ms:6.1f} ms  [发送端] 忽略过时 ACK({b})")

    lines.append(
        f"核验：块 {target_block} 共发送 {send_count} 次（重传 {max(0, send_count - 1)} 次），"
        f"接收端写盘 {write_count} 次、去重补发 ACK {dup_count} 次。"
    )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=8192, help="演示文件字节数")
    parser.add_argument("--data-loss", type=float, default=0.3, help="数据方向丢包率（0～1）")
    parser.add_argument("--ack-loss", type=float, default=0.1, help="ACK 方向丢包率（0～1）")
    parser.add_argument("--seed", type=int, default=8, help="代理随机种子")
    parser.add_argument("--rto", type=float, default=0.1, help="初始重传超时时间（秒）")
    parser.add_argument("--adaptive-rto", action="store_true", help="启用 RFC 6298 自适应 RTO 与退避")
    args = parser.parse_args()
    if args.size < 0 or not 0.0 <= args.data_loss <= 1.0 or not 0.0 <= args.ack_loss <= 1.0 or args.rto <= 0:
        parser.error("参数范围非法：size>=0，丢包率须在 0～1 之间，rto>0")

    folder = Path(__file__).parent / "results" / ("demo-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    folder.mkdir(parents=True)
    source = folder / "source.bin"
    make_file(source, args.size)
    rto_label = f"自适应 RTO（初始 {args.rto * 1000:.0f} ms）" if args.adaptive_rto else f"固定 RTO={args.rto * 1000:.0f} ms"
    print(
        f"演示配置：{args.size} B 文件，数据方向丢包 {args.data_loss:.0%}，ACK 方向丢包 {args.ack_loss:.0%}，"
        f"seed={args.seed}，{rto_label}。",
        flush=True,
    )
    rows = []
    for mode in ["raw", "reliable"]:
        result = run_case(
            source, folder / mode, mode,
            Link(loss=args.data_loss), Link(loss=args.ack_loss),
            seed=args.seed, rto=args.rto, adaptive_rto=args.adaptive_rto,
        )
        rows.append(dict(scenario="demo", repeat=1, case=mode, **result))
        print(f"\n{mode}: 完整={result['file_complete']}，流程成功={result['success']}，耗时={result['elapsed_seconds']:.3f}s，"
              f"重传={result['retransmissions']}次", flush=True)
        print(f"源文件 MD5: {result['source_md5']}\n接收端 MD5: {result['received_md5']}", flush=True)
    with (folder / "raw.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summarize(folder)
    print("\n--- 日志微证据（单块重传与接收去重时间线）---", flush=True)
    print(format_retransmission_evidence(folder / "reliable"), flush=True)
    print(f"\n文件、日志、统计图保存在：{folder}")
    if not rows[1]["success"]:
        raise SystemExit("可靠传输失败，请查看事件日志")


if __name__ == "__main__":
    main()
