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


def format_retransmission_evidence(reliable_dir, target_block=None):
    reliable_dir = Path(reliable_dir)
    sender_events = _read_jsonl(reliable_dir / "sender.jsonl")
    channel_events = _read_jsonl(reliable_dir / "channel.jsonl")
    receiver_events = _read_jsonl(reliable_dir / "receiver.jsonl")

    def _ordered_unique(items):
        seen = []
        for item in items:
            if item is not None and item not in seen:
                seen.append(item)
        return seen

    if target_block is None:
        timeout_blocks = _ordered_unique(
            e.get("block") for e in sender_events if e.get("event") == "timeout"
        )
        dup_blocks = {e.get("block") for e in receiver_events if e.get("event") == "duplicate"}
        invalid_blocks = _ordered_unique(
            e.get("expected_block", e.get("block"))
            for e in sender_events if e.get("event") == "invalid_ack"
        )
        stale_blocks = _ordered_unique(
            e.get("expected_block", e.get("block"))
            for e in sender_events if e.get("event") == "stale_ack"
        )
        ack_issue_blocks = set(invalid_blocks) | set(stale_blocks)
        if not timeout_blocks and not invalid_blocks and not stale_blocks:
            return "本次演示未发生超时重传。"
        target_block = (
            next((b for b in timeout_blocks if b in dup_blocks and b in ack_issue_blocks), None)
            or next((b for b in timeout_blocks if b in dup_blocks), None)
            or next((b for b in timeout_blocks if b in ack_issue_blocks), None)
            or (timeout_blocks[0] if timeout_blocks else None)
            or (invalid_blocks[0] if invalid_blocks else None)
            or stale_blocks[0]
        )

    timeline = []
    for event in sender_events:
        ev = event.get("event")
        if ev in ("send", "timeout", "ack") and event.get("block") == target_block:
            timeline.append((event["time"], 0, "sender", event))
        elif ev == "invalid_ack" and event.get("expected_block", event.get("block")) == target_block:
            timeline.append((event["time"], 0, "sender", event))
        elif ev == "stale_ack" and (
            event.get("expected_block") == target_block or event.get("got_block") == target_block
        ):
            timeline.append((event["time"], 0, "sender", event))
    for event in channel_events:
        ev = event.get("event")
        if event.get("block") == target_block and (
            ev in ("drop", "corrupt") or (ev == "forward" and event.get("reordered"))
        ):
            timeline.append((event["time"], 1, "channel", event))
    for event in receiver_events:
        if event.get("block") == target_block and event.get("event") in ("write", "duplicate", "reject"):
            timeline.append((event["time"], 2, "receiver", event))

    if not timeline:
        return f"未找到块 {target_block} 的相关事件记录。"

    timeline.sort(key=lambda item: (item[0], item[1]))
    t0 = timeline[0][0]
    lines = []
    send_count = 0
    write_count = 0
    dup_count = 0
    invalid_ack_count = 0
    stale_ack_count = 0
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
        elif kind == "forward":
            dir_name = DIR_NAMES.get(event.get("direction"), str(event.get("direction")))
            actual_ms = float(event.get("actual_delay", 0.0)) * 1000.0
            lines.append(
                f"  +{rel_ms:6.1f} ms  [代理]   乱序转发{dir_name}报文块 {b} "
                f"(enqueue_id={event.get('enqueue_id')}, actual_delay={actual_ms:.1f}ms)"
            )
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
            invalid_ack_count += 1
            exp = event.get("expected_block", event.get("block"))
            lines.append(
                f"  +{rel_ms:6.1f} ms  [发送端] 等待块 {exp} 时丢弃损坏/无效 ACK (attempt={event.get('attempt', 0)})"
            )
        elif kind == "stale_ack":
            stale_ack_count += 1
            exp = event.get("expected_block", event.get("block"))
            got = event.get("got_block")
            got_kind = KIND_NAMES.get(event.get("got_kind"), str(event.get("got_kind")))
            lines.append(
                f"  +{rel_ms:6.1f} ms  [发送端] 等待块 {exp} 时忽略迟到/过时报文 "
                f"({got_kind} got_block={got}, attempt={event.get('attempt', 0)})"
            )

    summary = (
        f"核验：块 {target_block} 共发送 {send_count} 次（重传 {max(0, send_count - 1)} 次），"
        f"接收端写盘 {write_count} 次、去重补发 ACK {dup_count} 次"
    )
    if invalid_ack_count:
        summary += f"、丢弃损坏 ACK {invalid_ack_count} 次"
    if stale_ack_count:
        summary += f"、忽略迟到/过时 ACK {stale_ack_count} 次"
    lines.append(summary + "。")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=8192, help="演示文件字节数")
    parser.add_argument("--data-loss", type=float, default=0.3, help="数据方向丢包率（0～1）")
    parser.add_argument("--ack-loss", type=float, default=0.1, help="ACK 方向丢包率（0～1）")
    parser.add_argument("--data-corrupt", type=float, default=0.0, help="数据方向损坏率（0～1）")
    parser.add_argument("--ack-corrupt", type=float, default=0.0, help="ACK 方向损坏率（0～1）")
    parser.add_argument("--seed", type=int, default=8, help="代理随机种子")
    parser.add_argument("--rto", type=float, default=0.1, help="初始重传超时时间（秒）")
    parser.add_argument("--adaptive-rto", action="store_true", help="启用 RFC 6298 自适应 RTO 与退避")
    args = parser.parse_args()
    if (args.size < 0 or not 0.0 <= args.data_loss <= 1.0 or not 0.0 <= args.ack_loss <= 1.0
            or not 0.0 <= args.data_corrupt <= 1.0 or not 0.0 <= args.ack_corrupt <= 1.0 or args.rto <= 0):
        parser.error("参数范围非法：size>=0，丢包率与损坏率须在 0～1 之间，rto>0")

    folder = Path(__file__).parent / "results" / ("demo-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    folder.mkdir(parents=True)
    source = folder / "source.bin"
    make_file(source, args.size)
    rto_label = f"自适应 RTO（初始 {args.rto * 1000:.0f} ms）" if args.adaptive_rto else f"固定 RTO={args.rto * 1000:.0f} ms"
    corrupt_note = (
        f"，数据损坏 {args.data_corrupt:.0%}，ACK 损坏 {args.ack_corrupt:.0%}"
        if (args.data_corrupt or args.ack_corrupt) else ""
    )
    print(
        f"演示配置：{args.size} B 文件，数据方向丢包 {args.data_loss:.0%}，ACK 方向丢包 {args.ack_loss:.0%}"
        f"{corrupt_note}，seed={args.seed}，{rto_label}。",
        flush=True,
    )
    rows = []
    for mode in ["raw", "reliable"]:
        result = run_case(
            source, folder / mode, mode,
            Link(loss=args.data_loss, corrupt=args.data_corrupt),
            Link(loss=args.ack_loss, corrupt=args.ack_corrupt),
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
