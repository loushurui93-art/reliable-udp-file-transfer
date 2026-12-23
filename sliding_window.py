"""可选扩展：基于 RFT1 报文的独立选择重传（Selective Repeat）滑动窗口实现。

不修改默认停等协议 sender.py / receiver.py；仅用于 P2 对照实验比较窗口大小 1、4、8。
"""
import argparse
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import socket
import threading
import time

from channel import Channel, Link
from protocol import ACK, DATA, FIN, START, MAX_PAYLOAD, Packet, EventLog, address, md5_file

CLOCK_GRANULARITY = 0.02


def _percentiles(values):
    if not values:
        return None, None, None
    ordered = sorted(values)
    n = len(ordered)
    return tuple(ordered[math.ceil(p * n) - 1] for p in (0.50, 0.95, 0.99))


def send_file_window(source, destination, *, window_size=4, rto=0.5, retries=20,
                     block_size=1024, interval=0.001, timeout=600, session=None,
                     log=None, adaptive_rto=False, min_rto=0.05, max_rto=2.0, backoff=2.0):
    if type(window_size) is not int or not 1 <= window_size <= 64:
        raise ValueError("window_size 须为 1～64 之间的整数")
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
    total_blocks = math.ceil(file_size / block_size) if file_size else 0
    if total_blocks + 1 > 0xffffffff:
        raise ValueError("文件块号超出范围")
    digest = md5_file(source)
    session = secrets.randbits(64) if session is None else session
    events = EventLog(log)
    stats = dict(success=False, file_bytes=file_size, source_md5=digest, session=session,
                 window_size=window_size,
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

    def calc_rto(attempt):
        if adaptive_rto:
            return min(max_rto, max(min_rto, base_rto * (backoff ** attempt)))
        return rto

    def update_rtt(measured, attempt, used_rto):
        nonlocal srtt, rttvar, base_rto
        if attempt == 0:
            rtt_list.append(measured)
            if adaptive_rto:
                if srtt is None:
                    srtt = measured
                    rttvar = measured / 2.0
                else:
                    rttvar = 0.75 * rttvar + 0.25 * abs(srtt - measured)
                    srtt = 0.875 * srtt + 0.125 * measured
                base_rto = min(max_rto, max(min_rto, srtt + max(CLOCK_GRANULARITY, 4.0 * rttvar)))
        elif adaptive_rto:
            base_rto = used_rto

    def pace():
        nonlocal last_send
        pause = interval - (time.perf_counter() - last_send)
        if pause > 0:
            time.sleep(pause)
        if time.perf_counter() - started >= timeout:
            raise TimeoutError("达到整次传输时间上限")

    def transmit(packet, attempt, used_rto):
        nonlocal last_send
        wire = packet.encode()
        sock.send(wire)
        now = time.perf_counter()
        last_send = now
        stats["sent_packets"] += 1
        stats["sent_bytes"] += len(wire)
        if attempt:
            stats["retransmissions"] += 1
            stats["retransmitted_bytes"] += len(wire)
        events.write("send", kind=packet.kind, block=packet.block, seq=packet.seq,
                     attempt=attempt, bytes=len(wire), rto=round(used_rto, 6),
                     window_size=window_size)
        return now, wire

    def exchange_single(packet):
        for attempt in range(retries + 1):
            pace()
            used_rto = calc_rto(attempt)
            sent_at, _ = transmit(packet, attempt, used_rto)
            deadline = min(sent_at + used_rto, started + timeout)
            attempt_invalid = 0
            attempt_stale = 0
            attempt_icmp = 0
            try:
                while time.perf_counter() < deadline:
                    sock.settimeout(max(0.000001, deadline - time.perf_counter()))
                    try:
                        received = sock.recv(65535)
                    except socket.timeout:
                        break
                    except ConnectionResetError:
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
                        measured = time.perf_counter() - sent_at
                        update_rtt(measured, attempt, used_rto)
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
                    matched = bool(is_late and ack.block in timed_out_blocks)
                    if matched:
                        stats["late_acks"] += 1
                        spurious_blocks.add(ack.block)
                    events.write("stale_ack", block=packet.block, expected_block=packet.block,
                                 got_kind=ack.kind, got_block=ack.block,
                                 late_ack=is_late, matched_timeout=matched, attempt=attempt)
            finally:
                stats["ack_wait_seconds"] += time.perf_counter() - sent_at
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
                hint = "no_reply_before_rto"
            events.write("timeout", block=packet.block, expected_block=packet.block,
                         attempt=attempt, rto=round(used_rto, 6), hint=hint)
        raise TimeoutError(f"块 {packet.block} 在 {retries} 次重传后仍未获得确认")

    try:
        metadata = {"size": file_size, "block_size": block_size,
                    "rto": rto, "retries": retries, "window_size": window_size}
        if adaptive_rto:
            metadata.update({"adaptive_rto": True, "max_rto": max_rto, "backoff": backoff})
        exchange_single(Packet(START, session, 0, json.dumps(metadata).encode()))

        if total_blocks > 0:
            base = 1
            next_block = 1
            inflight = {}
            with source.open("rb") as file:
                while base <= total_blocks:
                    now = time.perf_counter()
                    if now - started >= timeout:
                        raise TimeoutError("达到整次传输时间上限")

                    while next_block <= total_blocks and next_block < base + window_size:
                        pause = interval - (time.perf_counter() - last_send)
                        if pause > 0 and not inflight:
                            time.sleep(pause)
                        elif pause > 0:
                            break
                        payload = file.read(block_size)
                        used_rto = calc_rto(0)
                        pkt = Packet(DATA, session, next_block, payload)
                        sent_at, wire = transmit(pkt, 0, used_rto)
                        inflight[next_block] = dict(
                            packet=pkt, sent_at=sent_at, attempt=0,
                            rto=used_rto, deadline=min(sent_at + used_rto, started + timeout),
                            invalid=0, stale=0, icmp=0,
                        )
                        next_block += 1

                    now = time.perf_counter()
                    for blk in sorted(list(inflight)):
                        entry = inflight[blk]
                        if now >= entry["deadline"]:
                            stats["timeouts"] += 1
                            timed_out_blocks.add(blk)
                            if entry["invalid"] > 0:
                                hint = "invalid_ack_received"
                                stats["timeouts_with_invalid_ack"] += 1
                            elif entry["stale"] > 0:
                                hint = "stale_ack_received"
                                stats["timeouts_with_stale_ack"] += 1
                            elif entry["icmp"] > 0:
                                hint = "icmp_unreachable"
                            else:
                                hint = "no_reply_before_rto"
                            events.write("timeout", block=blk, expected_block=blk,
                                         attempt=entry["attempt"], rto=round(entry["rto"], 6),
                                         hint=hint)
                            if entry["attempt"] >= retries:
                                raise TimeoutError(f"块 {blk} 在 {retries} 次重传后仍未获得确认")
                            entry["attempt"] += 1
                            entry["invalid"] = 0
                            entry["stale"] = 0
                            entry["icmp"] = 0
                            used_rto = calc_rto(entry["attempt"])
                            sent_at, _ = transmit(entry["packet"], entry["attempt"], used_rto)
                            entry["sent_at"] = sent_at
                            entry["rto"] = used_rto
                            entry["deadline"] = min(sent_at + used_rto, started + timeout)
                            now = time.perf_counter()

                    now = time.perf_counter()
                    wait_limits = [entry["deadline"] - now for entry in inflight.values()]
                    if next_block <= total_blocks and next_block < base + window_size:
                        wait_limits.append(max(0.0, interval - (now - last_send)))
                    wait_time = max(0.0001, min(wait_limits + [max(0.0001, started + timeout - now)]))
                    sock.settimeout(wait_time)
                    wait_start = time.perf_counter()
                    try:
                        received = sock.recv(65535)
                    except socket.timeout:
                        stats["ack_wait_seconds"] += time.perf_counter() - wait_start
                        continue
                    except ConnectionResetError:
                        stats["icmp_unreachable"] += 1
                        for entry in inflight.values():
                            entry["icmp"] += 1
                        events.write("icmp_unreachable", block=base, attempt=0)
                        wait = min(0.005, wait_time)
                        if wait > 0:
                            time.sleep(wait)
                        stats["ack_wait_seconds"] += time.perf_counter() - wait_start
                        continue
                    stats["ack_wait_seconds"] += time.perf_counter() - wait_start
                    now = time.perf_counter()
                    try:
                        ack = Packet.decode(received)
                    except ValueError as exc:
                        stats["invalid_acks"] += 1
                        for entry in inflight.values():
                            entry["invalid"] += 1
                        events.write("invalid_ack", block=base, expected_block=base,
                                     attempt=0, reason=str(exc))
                        continue
                    if (ack.kind == ACK and ack.session == session and ack.payload == b""
                            and ack.block in inflight):
                        entry = inflight.pop(ack.block)
                        measured = now - entry["sent_at"]
                        update_rtt(measured, entry["attempt"], entry["rto"])
                        events.write("ack", block=ack.block, seq=ack.seq, attempt=entry["attempt"],
                                     rtt=round(measured, 6) if entry["attempt"] == 0 else None,
                                     srtt=round(srtt, 6) if srtt is not None else None,
                                     rttvar=round(rttvar, 6) if rttvar is not None else None,
                                     rto=round(base_rto, 6))
                        while base <= total_blocks and base < next_block and base not in inflight:
                            base += 1
                    else:
                        stats["stale_acks"] += 1
                        is_late = (ack.kind == ACK and ack.session == session
                                   and ack.payload == b"" and ack.block < base)
                        matched = bool(is_late and ack.block in timed_out_blocks)
                        if matched:
                            stats["late_acks"] += 1
                            spurious_blocks.add(ack.block)
                        events.write("stale_ack", block=base, expected_block=base,
                                     got_kind=ack.kind, got_block=ack.block,
                                     late_ack=is_late, matched_timeout=matched, attempt=0)

        exchange_single(Packet(FIN, session, total_blocks + 1, digest.encode("ascii")))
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
            stats["rtt_samples"] = len(ordered)
            stats["rtt_min_seconds"] = ordered[0]
            stats["rtt_mean_seconds"] = sum(ordered) / len(ordered)
            stats["rtt_max_seconds"] = ordered[-1]
            p50, p95, p99 = _percentiles(ordered)
            stats["rtt_p50_seconds"] = p50
            stats["rtt_p95_seconds"] = p95
            stats["rtt_p99_seconds"] = p99
        events.write("result", **stats)
        events.close()
        sock.close()
    return stats


class WindowReceiver:
    def __init__(self, output, bind=("127.0.0.1", 9002), *, log=None,
                 idle_timeout=30, overwrite=False):
        self.output = Path(output)
        self.partial = Path(str(self.output) + ".part")
        if not overwrite and (self.output.exists() or self.partial.exists()):
            raise FileExistsError(f"输出已存在：{self.output}（或 .part 文件）")
        self.output.parent.mkdir(parents=True, exist_ok=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
        self.sock.bind(bind)
        self.sock.settimeout(0.02)
        self.address = self.sock.getsockname()
        self.stop = threading.Event()
        self.events = EventLog(log)
        self.idle_timeout = idle_timeout
        self.stats = dict(success=False, received_bytes=0, written_blocks=0, duplicates=0,
                          duplicate_start=0, duplicate_data=0, duplicate_fin=0,
                          buffered_out_of_order=0,
                          invalid_packets=0, rejected_packets=0, ack_bytes=0,
                          received_md5="", linger_seconds=0.0, error="")
        self.session = None
        self.peer = None
        self.expected = 1
        self.window_size = 1
        self.total_blocks = 0
        self.buffer = {}
        self.file = None
        self.digest = hashlib.md5()
        self.metadata = None
        self.completed_at = None
        self.linger = 0.0

    def ack(self, packet):
        wire = Packet(ACK, packet.session, packet.block).encode()
        self.sock.sendto(wire, self.peer)
        self.stats["ack_bytes"] += len(wire)
        self.events.write("ack", block=packet.block, seq=packet.seq)

    def reject(self, reason, kind=None, block=None):
        self.stats["rejected_packets"] += 1
        self.events.write("reject", reason=reason, kind=kind, block=block)

    def process(self, wire, peer):
        try:
            packet = Packet.decode(wire)
        except ValueError:
            self.stats["invalid_packets"] += 1
            self.events.write("invalid")
            return
        if self.session is None:
            if packet.kind != START or packet.block != 0:
                self.reject("before_start", packet.kind, packet.block)
                return
            try:
                metadata = json.loads(packet.payload)
                size, block_size = metadata["size"], metadata["block_size"]
                rto, retries = metadata["rto"], metadata["retries"]
                window_size = metadata.get("window_size", 1)
                adaptive = metadata.get("adaptive_rto", False)
                if (type(size) is not int or size < 0 or type(block_size) is not int
                        or not 1 <= block_size <= MAX_PAYLOAD or type(retries) is not int
                        or not 0 <= retries <= 1000 or type(window_size) is not int
                        or not 1 <= window_size <= 64 or isinstance(rto, bool)
                        or not isinstance(rto, (int, float))
                        or not math.isfinite(rto) or not 0 < rto <= 60
                        or type(adaptive) is not bool):
                    raise ValueError("不合法的 START 元数据")
                if adaptive:
                    max_rto = metadata["max_rto"]
                    backoff = metadata.get("backoff", 2.0)
                    if (isinstance(max_rto, bool) or not isinstance(max_rto, (int, float))
                            or not math.isfinite(max_rto) or not 0 < max_rto <= 60
                            or isinstance(backoff, bool) or not isinstance(backoff, (int, float))
                            or not math.isfinite(backoff) or not 1 <= backoff <= 10):
                        raise ValueError("不合法的自适应 RTO 元数据")
            except (ValueError, KeyError, TypeError):
                self.reject("bad_start_metadata", packet.kind, packet.block)
                return
            self.metadata = metadata
            self.window_size = window_size
            self.total_blocks = math.ceil(size / block_size) if size else 0
            self.session, self.peer = packet.session, peer
            self.file = self.partial.open("wb")
            if adaptive:
                self.linger = min(120.0, max(rto, metadata["max_rto"]) * (retries + 1) + 2)
            else:
                self.linger = rto * (retries + 1) + 2
            self.stats["linger_seconds"] = round(self.linger, 6)
            self.events.write("start", session=self.session, linger=round(self.linger, 6), **metadata)
            self.ack(packet)
            return
        if packet.session != self.session or peer != self.peer:
            self.reject("session_or_peer_mismatch", packet.kind, packet.block)
            return
        if packet.kind == START and packet.block == 0:
            self.stats["duplicates"] += 1
            self.stats["duplicate_start"] += 1
            self.events.write("duplicate", kind=START, block=packet.block)
            self.ack(packet)
        elif packet.kind == DATA:
            if 1 <= packet.block < self.expected:
                self.stats["duplicates"] += 1
                self.stats["duplicate_data"] += 1
                self.events.write("duplicate", kind=DATA, block=packet.block)
                self.ack(packet)
            elif (self.expected <= packet.block < self.expected + self.window_size
                  and packet.block <= self.total_blocks and not self.stats["success"]):
                offset = (packet.block - 1) * self.metadata["block_size"]
                needed = min(self.metadata["block_size"], self.metadata["size"] - offset)
                if needed <= 0 or len(packet.payload) != needed:
                    self.reject("bad_payload_length", packet.kind, packet.block)
                    return
                if packet.block in self.buffer:
                    self.stats["duplicates"] += 1
                    self.stats["duplicate_data"] += 1
                    self.events.write("duplicate", kind=DATA, block=packet.block)
                    self.ack(packet)
                    return
                self.buffer[packet.block] = packet.payload
                if packet.block != self.expected:
                    self.stats["buffered_out_of_order"] += 1
                    self.events.write("buffer", block=packet.block, expected=self.expected)
                self.ack(packet)
                while self.expected in self.buffer:
                    payload = self.buffer.pop(self.expected)
                    self.file.write(payload)
                    self.digest.update(payload)
                    self.stats["received_bytes"] += len(payload)
                    self.stats["written_blocks"] += 1
                    self.events.write("write", block=self.expected, bytes=len(payload))
                    self.expected += 1
            else:
                self.reject("unexpected_data_block", packet.kind, packet.block)
        elif packet.kind == FIN and packet.block == self.expected:
            if self.stats["success"]:
                if packet.payload == self.digest.hexdigest().encode():
                    self.stats["duplicates"] += 1
                    self.stats["duplicate_fin"] += 1
                    self.events.write("duplicate", kind=FIN, block=packet.block)
                    self.ack(packet)
                else:
                    self.reject("duplicate_fin_md5_mismatch", packet.kind, packet.block)
                return
            if (self.stats["received_bytes"] == self.metadata["size"]
                    and packet.payload == self.digest.hexdigest().encode()):
                self.file.flush()
                self.file.close()
                os.replace(self.partial, self.output)
                self.stats["success"] = True
                self.stats["received_md5"] = self.digest.hexdigest()
                self.stats["error"] = ""
                self.completed_at = time.perf_counter()
                self.events.write("complete", md5=self.digest.hexdigest())
                self.ack(packet)
            else:
                self.stats["error"] = "FIN 长度或 MD5 校验失败"
                self.reject("fin_integrity_failed", packet.kind, packet.block)
                self.events.write("integrity_failed", expected_size=self.metadata["size"],
                                  received_bytes=self.stats["received_bytes"],
                                  computed_md5=self.digest.hexdigest())
        else:
            self.reject("unexpected_packet", packet.kind, packet.block)

    def run(self):
        last_activity = time.perf_counter()
        try:
            while not self.stop.is_set():
                now = time.perf_counter()
                if self.completed_at is not None:
                    if now - self.completed_at >= self.linger:
                        break
                elif now - last_activity >= self.idle_timeout:
                    self.stats["error"] = "接收等待超时"
                    break
                try:
                    wire, peer = self.sock.recvfrom(65535)
                except socket.timeout:
                    continue
                last_activity = time.perf_counter()
                self.process(wire, peer)
        except OSError as exc:
            self.stats["error"] = str(exc)
        finally:
            if self.file and not self.file.closed:
                self.file.close()
            self.events.write("result", **self.stats)
            self.events.close()
            self.sock.close()


def _target_loss_rate(link):
    if link.burst is None:
        return link.loss
    b = link.burst
    denom = b.good_to_bad + b.bad_to_good
    if denom <= 0:
        return b.good_loss
    return (b.bad_to_good * b.good_loss + b.good_to_bad * b.bad_loss) / denom


def _equal_files(a, b):
    if not Path(b).exists() or Path(a).stat().st_size != Path(b).stat().st_size:
        return False
    with Path(a).open("rb") as f, Path(b).open("rb") as g:
        while True:
            x, y = f.read(65536), g.read(65536)
            if x != y:
                return False
            if not x:
                return True


def run_window_case(source, folder, window_size=4, forward=None, backward=None, seed=1,
                    rto=0.5, retries=20, interval=0.001, fault=None, timeout=600,
                    block_size=1024, adaptive_rto=False, min_rto=0.05, max_rto=2.0):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    source = Path(source)
    output = folder / "received.bin"
    forward, backward = forward or Link(), backward or Link()
    receiver = WindowReceiver(output, ("127.0.0.1", 0), log=folder / "receiver.jsonl")
    proxy = Channel(receiver.address, ("127.0.0.1", 0), forward=forward, backward=backward,
                    seed=seed, log=folder / "channel.jsonl", fault=fault)
    threads = [threading.Thread(target=receiver.run), threading.Thread(target=proxy.run)]
    for t in threads:
        t.start()
    try:
        sent = send_file_window(source, proxy.address, window_size=window_size, rto=rto,
                                retries=retries, block_size=block_size, interval=interval,
                                timeout=timeout, log=folder / "sender.jsonl",
                                adaptive_rto=adaptive_rto, min_rto=min_rto, max_rto=max_rto)
        drained = proxy.drain(sent["sent_packets"], timeout=max(5, forward.delay +
                              backward.delay + forward.max_extra_delay + backward.max_extra_delay + 1))
    finally:
        proxy.stop.set()
        receiver.stop.set()
        for t in threads:
            t.join(3)
        if any(t.is_alive() for t in threads):
            raise RuntimeError("工作线程未退出")
    if proxy.error:
        raise RuntimeError(proxy.error)
    size = source.stat().st_size
    received_md5 = md5_file(output) if output.exists() else ""
    source_md5 = md5_file(source)
    identical = _equal_files(source, output)
    stats = receiver.stats
    file_complete = bool(identical and received_md5 == source_md5)
    complete = bool(sent["success"] and file_complete and drained)
    error = sent["error"] or stats.get("error", "")
    if not error and not drained:
        error = "代理未在收尾时限内排空"
    if not error and not file_complete:
        error = "接收文件未通过长度、MD5或逐字节检查"
    ack_bytes = stats.get("ack_bytes", 0)
    total_wire_bytes = sent["sent_bytes"] + ack_bytes
    overhead_bytes = total_wire_bytes - size if file_complete else None
    overhead_ratio = (overhead_bytes / size if size > 0 else 0.0) if file_complete else None
    result = dict(mode=f"window_{window_size}", window_size=window_size, seed=seed,
                  file_bytes=size, block_size=block_size,
                  rto_mode="adaptive" if adaptive_rto else "fixed",
                  rto_seconds=rto, final_rto_seconds=sent["final_rto_seconds"],
                  retries_limit=retries, interval_seconds=interval,
                  forward_loss_model="burst" if forward.burst is not None else "iid",
                  backward_loss_model="burst" if backward.burst is not None else "iid",
                  forward_target_loss_rate=round(_target_loss_rate(forward), 6),
                  backward_target_loss_rate=round(_target_loss_rate(backward), 6),
                  **{f"forward_{k}": v for k, v in asdict(forward).items()},
                  **{f"backward_{k}": v for k, v in asdict(backward).items()},
                  success=complete, file_complete=file_complete,
                  sender_success=sent["success"], bytes_equal=identical,
                  source_md5=source_md5, received_md5=received_md5,
                  received_bytes=output.stat().st_size if output.exists() else 0,
                  elapsed_seconds=sent["elapsed_seconds"],
                  goodput_bytes_per_second=size / sent["elapsed_seconds"] if complete else 0,
                  sent_packets=sent["sent_packets"], sent_bytes=sent["sent_bytes"],
                  retransmissions=sent["retransmissions"], retransmitted_bytes=sent["retransmitted_bytes"],
                  ack_wait_seconds=sent["ack_wait_seconds"],
                  ack_wait_ratio=(sent["ack_wait_seconds"] / sent["elapsed_seconds"]
                                  if sent["elapsed_seconds"] > 0 else 0.0),
                  total_wire_bytes=total_wire_bytes,
                  overhead_bytes=overhead_bytes, overhead_ratio=overhead_ratio,
                  rtt_samples=sent["rtt_samples"],
                  rtt_mean_seconds=sent["rtt_mean_seconds"],
                  rtt_min_seconds=sent["rtt_min_seconds"],
                  rtt_max_seconds=sent["rtt_max_seconds"],
                  rtt_p50_seconds=sent["rtt_p50_seconds"],
                  rtt_p95_seconds=sent["rtt_p95_seconds"],
                  rtt_p99_seconds=sent["rtt_p99_seconds"],
                  late_acks=sent["late_acks"],
                  spurious_timeout_blocks=sent["spurious_timeout_blocks"],
                  timeouts_with_invalid_ack=sent["timeouts_with_invalid_ack"],
                  timeouts_with_stale_ack=sent["timeouts_with_stale_ack"],
                  timeouts=sent["timeouts"], invalid_acks=sent["invalid_acks"],
                  stale_acks=sent["stale_acks"], icmp_unreachable=sent["icmp_unreachable"],
                  receiver_duplicates=stats["duplicates"],
                  receiver_invalid=stats["invalid_packets"],
                  receiver_written_blocks=stats["written_blocks"],
                  ack_bytes=ack_bytes, channel_drained=drained, error=error)
    for direction in ("f", "b"):
        for metric in ("received", "forwarded", "dropped", "corrupted", "delayed",
                       "loss_rate", "max_loss_streak", "reordered", "reorder_rate"):
            key = direction + "_" + metric
            result[key] = proxy.stats.get(key)
    (folder / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="role", required=True)
    recv = sub.add_parser("receive")
    recv.add_argument("output", type=Path)
    recv.add_argument("--bind", type=address, default=("127.0.0.1", 9002))
    recv.add_argument("--log", default="receiver.jsonl")
    recv.add_argument("--overwrite", action="store_true")
    snd = sub.add_parser("send")
    snd.add_argument("file", type=Path)
    snd.add_argument("--to", type=address, default=("127.0.0.1", 9001))
    snd.add_argument("--window", type=int, default=4)
    snd.add_argument("--rto", type=float, default=0.5)
    snd.add_argument("--retries", type=int, default=20)
    snd.add_argument("--block-size", type=int, default=1024)
    snd.add_argument("--interval", type=float, default=0.001)
    snd.add_argument("--adaptive-rto", action="store_true")
    snd.add_argument("--log", default="sender.jsonl")
    args = parser.parse_args()
    if args.role == "receive":
        receiver = WindowReceiver(args.output, args.bind, log=args.log, overwrite=args.overwrite)
        print(f"滑动窗口接收端监听 {receiver.address}", flush=True)
        receiver.run()
        print(json.dumps(receiver.stats, ensure_ascii=False, indent=2))
        raise SystemExit(0 if receiver.stats["success"] else 1)
    result = send_file_window(args.file, args.to, window_size=args.window, rto=args.rto,
                              retries=args.retries, block_size=args.block_size,
                              interval=args.interval, adaptive_rto=args.adaptive_rto, log=args.log)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["success"] else 1)


if __name__ == "__main__":
    main()
