"""发送端：每次只允许一个报文未被确认，超时重发相同字节。"""
import argparse
import json
import math
from pathlib import Path
import secrets
import socket
import time

from protocol import ACK, DATA, FIN, START, MAX_PAYLOAD, Packet, EventLog, address, md5_file

CLOCK_GRANULARITY = 0.02


def send_file(source, destination, *, rto=0.5, retries=20, block_size=1024,
              interval=0.001, timeout=600, session=None, log=None,
              adaptive_rto=False, min_rto=0.05, max_rto=2.0, backoff=2.0):
    if not math.isfinite(rto) or rto <= 0 or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("rto 和 timeout 必须为正数")
    if retries < 0 or not 1 <= block_size <= MAX_PAYLOAD or interval < 0:
        raise ValueError("重试次数、分块大小或发送间隔无效")
    if adaptive_rto:
        if (not math.isfinite(min_rto) or not math.isfinite(max_rto)
                or not 0 < min_rto <= max_rto <= 60):
            raise ValueError("自适应 RTO 上下限无效")
        if not math.isfinite(backoff) or not 1.0 <= backoff <= 10.0:
            raise ValueError("退避倍数须在 1.0～10.0 之间")
    source = Path(source)
    file_size = source.stat().st_size
    if math.ceil(file_size / block_size) + 1 > 0xffffffff:
        raise ValueError("文件块号超出范围")
    digest = md5_file(source)
    session = secrets.randbits(64) if session is None else session
    events = EventLog(log)
    stats = dict(success=False, file_bytes=file_size, source_md5=digest, session=session,
                 rto_mode="adaptive" if adaptive_rto else "fixed",
                 initial_rto_seconds=rto, final_rto_seconds=rto,
                 rtt_samples=0, rtt_min_seconds=0.0, rtt_mean_seconds=0.0, rtt_max_seconds=0.0,
                 rtt_p50_seconds=None, rtt_p95_seconds=None, rtt_p99_seconds=None,
                 icmp_unreachable=0,
                 late_acks=0, spurious_timeout_blocks=0,
                 timeouts_with_invalid_ack=0, timeouts_with_stale_ack=0,
                 sent_packets=0, sent_bytes=0, retransmissions=0, retransmitted_bytes=0,
                 timeouts=0, invalid_acks=0, stale_acks=0, ack_wait_seconds=0.0,
                 elapsed_seconds=0.0, error="")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
    sock.connect(destination)
    started = time.perf_counter()
    last_send = 0.0
    srtt = None
    rttvar = None
    base_rto = rto
    rtt_list = []
    timed_out_blocks = set()
    spurious_blocks = set()

    def exchange(packet):
        nonlocal last_send, srtt, rttvar, base_rto
        wire = packet.encode()
        for attempt in range(retries + 1):
            pause = interval - (time.perf_counter() - last_send)
            if pause > 0:
                time.sleep(pause)
            if time.perf_counter() - started >= timeout:
                raise TimeoutError("达到整次传输时间上限")
            attempt_rto = (min(max_rto, max(min_rto, base_rto * (backoff ** attempt)))
                           if adaptive_rto else rto)
            attempt_invalid = 0
            attempt_stale = 0
            attempt_icmp = 0
            sock.send(wire)
            last_send = time.perf_counter()
            stats["sent_packets"] += 1
            stats["sent_bytes"] += len(wire)
            if attempt:
                stats["retransmissions"] += 1
                stats["retransmitted_bytes"] += len(wire)
            events.write("send", kind=packet.kind, block=packet.block, seq=packet.seq,
                         attempt=attempt, bytes=len(wire), rto=round(attempt_rto, 6))
            deadline = min(last_send + attempt_rto, started + timeout)
            try:
                while time.perf_counter() < deadline:
                    sock.settimeout(max(0.000001, deadline - time.perf_counter()))
                    try:
                        received = sock.recv(65535)
                    except socket.timeout:
                        break
                    except ConnectionResetError:
                        # Windows 收到对端端口暂不可达 ICMP 时不能提前中止 RTO 等待，
                        # 否则会在数毫秒内耗尽全部重传次数。
                        stats["icmp_unreachable"] += 1
                        attempt_icmp += 1
                        events.write("icmp_unreachable", block=packet.block, attempt=attempt)
                        wait = min(0.005, max(0.0, deadline - time.perf_counter()))
                        if wait > 0:
                            time.sleep(wait)
                        continue
                    try:
                        ack = Packet.decode(received)
                    except ValueError as exc:
                        stats["invalid_acks"] += 1
                        attempt_invalid += 1
                        events.write("invalid_ack", block=packet.block, expected_block=packet.block,
                                     attempt=attempt, reason=str(exc))
                        continue
                    if (ack.kind, ack.session, ack.block, ack.payload) == (ACK, session, packet.block, b""):
                        measured = time.perf_counter() - last_send
                        if attempt == 0:
                            rtt_list.append(measured)
                            if adaptive_rto:
                                if srtt is None:
                                    srtt = measured
                                    rttvar = measured / 2.0
                                else:
                                    rttvar = 0.75 * rttvar + 0.25 * abs(srtt - measured)
                                    srtt = 0.875 * srtt + 0.125 * measured
                                base_rto = min(max_rto, max(min_rto,
                                               srtt + max(CLOCK_GRANULARITY, 4.0 * rttvar)))
                        elif adaptive_rto:
                            # Karn 规则：重传过的报文存在歧义，不更新 SRTT/RTTVAR，保留退避后超时值。
                            base_rto = attempt_rto
                        events.write("ack", block=ack.block, seq=ack.seq, attempt=attempt,
                                     rtt=round(measured, 6) if attempt == 0 else None,
                                     srtt=round(srtt, 6) if srtt is not None else None,
                                     rttvar=round(rttvar, 6) if rttvar is not None else None,
                                     rto=round(base_rto, 6))
                        return
                    stats["stale_acks"] += 1
                    attempt_stale += 1
                    is_late = (ack.kind == ACK and ack.session == session
                               and ack.payload == b"" and ack.block < packet.block)
                    matched_timeout = bool(is_late and ack.block in timed_out_blocks)
                    if matched_timeout:
                        stats["late_acks"] += 1
                        spurious_blocks.add(ack.block)
                    events.write("stale_ack", block=packet.block, expected_block=packet.block,
                                 got_kind=ack.kind, got_block=ack.block,
                                 got_session_match=(ack.session == session),
                                 late_ack=is_late, matched_timeout=matched_timeout,
                                 attempt=attempt)
            finally:
                stats["ack_wait_seconds"] += time.perf_counter() - last_send
            stats["timeouts"] += 1
            timed_out_blocks.add(packet.block)
            if attempt_invalid > 0:
                hint = "invalid_ack_received"
                stats["timeouts_with_invalid_ack"] += 1
            elif attempt_stale > 0:
                hint = "stale_ack_received"
                stats["timeouts_with_stale_ack"] += 1
            elif attempt_icmp > 0:
                hint = "icmp_unreachable"
            else:
                # 超时只表示在 RTO 截止前未收到匹配 ACK，不直接等同于报文丢失。
                hint = "no_reply_before_rto"
            events.write("timeout", block=packet.block, expected_block=packet.block,
                         attempt=attempt, rto=round(attempt_rto, 6),
                         attempt_invalid_acks=attempt_invalid,
                         attempt_stale_acks=attempt_stale,
                         attempt_icmp_unreachable=attempt_icmp,
                         hint=hint)
        raise TimeoutError(f"块 {packet.block} 在 {retries} 次重传后仍未获得确认")

    try:
        metadata = {"size": file_size, "block_size": block_size,
                    "rto": rto, "retries": retries}
        if adaptive_rto:
            metadata.update({"adaptive_rto": True, "max_rto": max_rto, "backoff": backoff})
        exchange(Packet(START, session, 0, json.dumps(metadata).encode()))
        block = 1
        with source.open("rb") as file:
            for payload in iter(lambda: file.read(block_size), b""):
                exchange(Packet(DATA, session, block, payload))
                block += 1
        exchange(Packet(FIN, session, block, digest.encode("ascii")))
        stats["success"] = True
    except (TimeoutError, OSError) as exc:
        stats["error"] = str(exc)
        events.write("failed", reason=str(exc))
    finally:
        stats["elapsed_seconds"] = time.perf_counter() - started
        stats["final_rto_seconds"] = base_rto
        stats["spurious_timeout_blocks"] = len(spurious_blocks)
        if rtt_list:
            ordered = sorted(rtt_list)
            n = len(ordered)
            stats["rtt_samples"] = n
            stats["rtt_min_seconds"] = ordered[0]
            stats["rtt_mean_seconds"] = sum(ordered) / n
            stats["rtt_max_seconds"] = ordered[-1]
            stats["rtt_p50_seconds"] = ordered[math.ceil(0.50 * n) - 1]
            stats["rtt_p95_seconds"] = ordered[math.ceil(0.95 * n) - 1]
            stats["rtt_p99_seconds"] = ordered[math.ceil(0.99 * n) - 1]
        events.write("result", **stats)
        events.close()
        sock.close()
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--to", type=address, default=("127.0.0.1", 9001))
    parser.add_argument("--rto", type=float, default=0.5)
    parser.add_argument("--retries", type=int, default=20)
    parser.add_argument("--block-size", type=int, default=1024)
    parser.add_argument("--interval", type=float, default=0.001)
    parser.add_argument("--adaptive-rto", action="store_true")
    parser.add_argument("--min-rto", type=float, default=0.05)
    parser.add_argument("--max-rto", type=float, default=2.0)
    parser.add_argument("--log", default="sender.jsonl")
    args = parser.parse_args()
    result = send_file(args.file, args.to, rto=args.rto, retries=args.retries,
                       block_size=args.block_size, interval=args.interval,
                       adaptive_rto=args.adaptive_rto, min_rto=args.min_rto,
                       max_rto=args.max_rto, log=args.log)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["success"] else 1)


if __name__ == "__main__":
    main()
