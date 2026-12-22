"""双向 UDP 代理：先丢包，再翻转比特，再延迟；不重算应用校验和。"""
import argparse
from collections import Counter
from dataclasses import asdict, dataclass
import heapq
import json
import math
import random
import select
import socket
import threading
import time

from protocol import Packet, EventLog, address


def check_probabilities(*values):
    if any(not math.isfinite(x) or not 0 <= x <= 1 for x in values):
        raise ValueError("概率必须在 0～1 之间")


@dataclass(frozen=True)
class GilbertElliott:
    """按到包次数转移，初态 good。默认稳态坏状态占比 20%，平均丢包率 10%。"""
    good_to_bad: float = 0.05
    bad_to_good: float = 0.20
    good_loss: float = 0.0
    bad_loss: float = 0.50

    def __post_init__(self):
        check_probabilities(self.good_to_bad, self.bad_to_good, self.good_loss, self.bad_loss)


@dataclass(frozen=True)
class Link:
    loss: float = 0.0
    corrupt: float = 0.0
    delay: float = 0.0
    reorder: float = 0.0
    max_extra_delay: float = 0.8
    burst: GilbertElliott | None = None

    def __post_init__(self):
        check_probabilities(self.loss, self.corrupt, self.reorder)
        if self.burst is not None and self.loss:
            raise ValueError("同一方向不能同时设置独立丢包率和突发丢包模型")
        if any(not math.isfinite(x) or x < 0 for x in [self.delay, self.max_extra_delay]):
            raise ValueError("时延不能为负或无穷")


class Channel:
    def __init__(self, receiver, bind=("127.0.0.1", 9001), *, forward=None, backward=None,
                 seed=1, log=None, fault=None):
        self.receiver = receiver
        self.sender = None
        self.links = {"f": forward or Link(), "b": backward or Link()}
        self.rng = {"f": random.Random(seed * 2), "b": random.Random(seed * 2 + 1)}
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
        self.sock.bind(bind)
        self.address = self.sock.getsockname()
        self.stop = threading.Event()
        self.events = EventLog(log)
        self.stats = Counter()
        self.bad_state = {"f": False, "b": False}
        self.loss_streak = Counter()
        self.max_forwarded_id = Counter()
        for direction in self.links:
            for metric in ("received", "forwarded", "dropped", "max_loss_streak", "reordered"):
                self.stats[f"{direction}_{metric}"] = 0
        self.queue = []
        self.counter = 0
        self.pending = 0
        self.last_received = time.perf_counter()
        self.occurrences = Counter()
        # 单元测试用定点故障；返回 {drop, corrupt, delay} 覆盖随机故障。
        self.fault = fault
        self.error = None
        self.events.write("config", seed=seed, forward=asdict(self.links["f"]),
                          backward=asdict(self.links["b"]))

    def enqueue(self, wire, peer):
        if peer == self.receiver:
            if self.sender is None:
                return
            direction, destination = "b", self.sender
        else:
            if self.sender is None:
                self.sender = peer
            if peer != self.sender:
                self.stats["foreign_packets"] += 1
                return
            direction, destination = "f", self.receiver
        self.stats[direction + "_received"] += 1
        self.last_received = time.perf_counter()
        try:
            packet = Packet.decode(wire)
        except ValueError:
            packet = None
        key = (direction, packet.kind if packet else 0, packet.block if packet else -1)
        self.occurrences[key] += 1
        link, rng = self.links[direction], self.rng[direction]
        # 独立模式保持原有随机数调用顺序。突发模式按当前状态判丢，再为下一包转移。
        if link.burst is None:
            state = None
            drop = rng.random() < link.loss
        else:
            bad = self.bad_state[direction]
            state = "bad" if bad else "good"
            loss = link.burst.bad_loss if bad else link.burst.good_loss
            drop = rng.random() < loss
            transition = link.burst.bad_to_good if bad else link.burst.good_to_bad
            if rng.random() < transition:
                self.bad_state[direction] = not bad
        corrupt = rng.random() < link.corrupt
        delay = link.delay
        if rng.random() < link.reorder:
            delay += rng.uniform(0, link.max_extra_delay)
        special = self.fault(direction, packet, self.occurrences[key]) if self.fault else None
        if special is not None:
            drop = special.get("drop", False)
            corrupt = special.get("corrupt", False)
            delay = special.get("delay", 0)
        fields = dict(direction=direction, kind=packet.kind if packet else None,
                      block=packet.block if packet else None, occurrence=self.occurrences[key],
                      bytes=len(wire))
        if state is not None:
            fields["loss_state"] = state
        if drop:
            self.stats[direction + "_dropped"] += 1
            self.loss_streak[direction] += 1
            metric = direction + "_max_loss_streak"
            self.stats[metric] = max(self.stats[metric], self.loss_streak[direction])
            self.events.write("drop", **fields)
            return
        self.loss_streak[direction] = 0
        if corrupt and wire:
            damaged = bytearray(wire)
            bit = rng.randrange(len(wire) * 8)
            damaged[bit // 8] ^= 1 << (bit % 8)
            wire = bytes(damaged)
            self.stats[direction + "_corrupted"] += 1
            self.events.write("corrupt", bit=bit, **fields)
        if delay:
            self.stats[direction + "_delayed"] += 1
        enqueued_at = time.perf_counter()
        self.counter += 1
        fields["enqueue_id"] = self.counter
        heapq.heappush(self.queue, (enqueued_at + delay, self.counter, enqueued_at, delay,
                                    wire, destination, fields))
        self.pending = len(self.queue)
        self.events.write("schedule", delay=delay, **fields)

    @staticmethod
    def _wait_short(remaining):
        # 有新包时由调用方直接收包。空闲时每次至多睡 1 ms，最后 0.5 ms 让出时间片。
        time.sleep(min(0.001, max(0.0, remaining - 0.0005)))

    def _finish_rates(self):
        for d in self.links:
            received = self.stats[d + "_received"]
            forwarded = self.stats[d + "_forwarded"]
            self.stats[d + "_loss_rate"] = self.stats[d + "_dropped"] / received if received else None
            self.stats[d + "_reorder_rate"] = self.stats[d + "_reordered"] / forwarded if forwarded else None

    def run(self):
        try:
            while not self.stop.is_set():
                now = time.perf_counter()
                while self.queue and self.queue[0][0] <= now:
                    _, seq, enqueued_at, target_delay, wire, destination, fields = heapq.heappop(self.queue)
                    self.sock.sendto(wire, destination)
                    actual_delay = time.perf_counter() - enqueued_at
                    direction = fields["direction"]
                    reordered = seq < self.max_forwarded_id[direction]
                    if reordered:
                        self.stats[direction + "_reordered"] += 1
                    else:
                        self.max_forwarded_id[direction] = seq
                    self.stats[direction + "_forwarded"] += 1
                    self.events.write("forward", reordered=reordered, target_delay=round(target_delay, 6),
                                      actual_delay=round(actual_delay, 6), **fields)
                    now = time.perf_counter()
                self.pending = len(self.queue)
                if not self.queue:
                    readable, _, _ = select.select([self.sock], [], [], 0.01)
                else:
                    remaining = self.queue[0][0] - now
                    if remaining > 0.016:
                        # 提前在 Windows 约 15.6 ms 的系统时钟滴答前醒来，避免固定过冲。
                        readable, _, _ = select.select([self.sock], [], [], min(0.01, remaining - 0.015))
                    else:
                        readable, _, _ = select.select([self.sock], [], [], 0)
                        if not readable and remaining > 0:
                            self._wait_short(remaining)
                if readable:
                    try:
                        wire, peer = self.sock.recvfrom(65535)
                    except ConnectionResetError:
                        # Windows 会把发送到已退出端点的迟到 ACK 产生的 ICMP
                        # 转成 recvfrom 异常；不应因此丢弃其他已排队报文。
                        self.stats["closed_peer_notifications"] += 1
                        self.events.write("closed_peer")
                        continue
                    self.enqueue(wire, peer)
        except OSError as exc:
            self.error = str(exc)
        finally:
            self._finish_rates()
            self.events.write("result", **dict(self.stats), error=self.error)
            self.events.close()
            self.sock.close()

    def drain(self, expected_forward, timeout=5):
        """仅供本机实验驱动收尾；此接口不参与可靠协议的成功判定。"""
        deadline = time.perf_counter() + timeout
        while time.perf_counter() < deadline:
            if (self.stats["f_received"] >= expected_forward and self.pending == 0
                    and time.perf_counter() - self.last_received > 0.06):
                return True
            time.sleep(0.01)
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", type=address, default=("127.0.0.1", 9001))
    parser.add_argument("--receiver", type=address, default=("127.0.0.1", 9002))
    for prefix in ["data", "ack"]:
        loss = parser.add_mutually_exclusive_group()
        loss.add_argument(f"--{prefix}-loss", type=float, default=0)
        loss.add_argument(f"--{prefix}-burst", type=float, nargs=4,
                          metavar=("G2B", "B2G", "LOSS_G", "LOSS_B"),
                          help="突发丢包：良转差、差转良、良态丢包、差态丢包概率")
        parser.add_argument(f"--{prefix}-corrupt", type=float, default=0)
        parser.add_argument(f"--{prefix}-delay-ms", type=float, default=0)
        parser.add_argument(f"--{prefix}-reorder", type=float, default=0)
    parser.add_argument("--max-extra-delay-ms", type=float, default=800)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--log", default="channel.jsonl")
    args = parser.parse_args()
    def link(prefix):
        burst = getattr(args, prefix + "_burst")
        return Link(getattr(args, prefix + "_loss"), getattr(args, prefix + "_corrupt"),
                    getattr(args, prefix + "_delay_ms") / 1000,
                    getattr(args, prefix + "_reorder"), args.max_extra_delay_ms / 1000,
                    burst=GilbertElliott(*burst) if burst else None)
    try:
        forward, backward = link("data"), link("ack")
    except ValueError as exc:
        parser.error(str(exc))
    proxy = Channel(args.receiver, args.bind, forward=forward, backward=backward, seed=args.seed, log=args.log)
    print(f"弱网代理 {proxy.address} -> {args.receiver}，Ctrl+C 结束。", flush=True)
    try:
        proxy.run()
    except KeyboardInterrupt:
        pass
    print(json.dumps(dict(proxy.stats), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
