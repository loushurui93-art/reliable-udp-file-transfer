"""弱网代理的逐包判断和实测统计。队列测试固定逻辑时间，避免依赖机器调度。"""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import random
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

from channel import Channel, GilbertElliott, Link, main
from experiment import make_file, run_case
from protocol import ACK, DATA, Packet


class ChannelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def replay(self, arrivals, **kwargs):
        log = self.root / "channel.jsonl"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender, \
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
            sender.bind(("127.0.0.1", 0))
            receiver.bind(("127.0.0.1", 0))
            with patch("channel.time.perf_counter", return_value=1.0):
                proxy = Channel(receiver.getsockname(), ("127.0.0.1", 0), log=log, **kwargs)
                for direction, block in arrivals:
                    kind, peer = (DATA, sender) if direction == "f" else (ACK, receiver)
                    proxy.enqueue(Packet(kind, 1, block).encode(), peer.getsockname())

            def stop_when_empty(*args):
                self.assertFalse(proxy.queue)
                proxy.stop.set()
                return [], [], []

            with patch("channel.time.perf_counter", return_value=10.0), \
                    patch("channel.select.select", side_effect=stop_when_empty):
                proxy.run()
            self.assertIsNone(proxy.error)
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def test_burst_state_transitions_and_direction_isolation(self):
        alternating = Link(burst=GilbertElliott(1, 1, 0, 1))
        stuck_bad = Link(burst=GilbertElliott(1, 0, 0, 1))
        events = self.replay([(d, i) for i in range(4) for d in "fb"],
                             forward=alternating, backward=stuck_bad, seed=33)
        self.assertEqual(events[0]["seed"], 33)
        self.assertEqual(events[0]["backward"]["burst"]["bad_to_good"], 0)
        self.assertEqual([e["loss_state"] for e in events if e["event"] == "drop"], ["bad"] * 5)
        result = events[-1]
        self.assertEqual((result["f_loss_rate"], result["b_loss_rate"]), (0.5, 0.75))
        self.assertEqual((result["f_max_loss_streak"], result["b_max_loss_streak"]), (1, 3))

    def test_reorder_uses_max_per_direction_and_counts_every_copy(self):
        def fault(direction, packet, occurrence):
            delays = {"f": [3, 2, 1], "b": [0, 4]}
            return {"delay": delays[direction][occurrence - 1]}

        events = self.replay([(d, 7) for d in "fbfbf"], fault=fault)
        forwarded = [e for e in events if e["event"] == "forward"]
        self.assertEqual([e["enqueue_id"] for e in forwarded], [2, 5, 3, 1, 4])
        self.assertEqual([e["reordered"] for e in forwarded], [False, False, True, True, False])
        result = events[-1]
        self.assertEqual((result["f_reordered"], result["f_reorder_rate"]), (2, 2 / 3))
        self.assertEqual((result["b_reordered"], result["b_reorder_rate"]), (0, 0))

    def test_empty_direction_and_all_losses(self):
        result = self.replay([("f", 1)] * 4, forward=Link(loss=1))[-1]
        self.assertEqual((result["f_loss_rate"], result["f_max_loss_streak"]), (1, 4))
        for key in ("f_reorder_rate", "b_loss_rate", "b_reorder_rate"):
            self.assertIsNone(result[key])

    def test_independent_seed_sequence_and_burst_repeatability(self):
        arrivals = [("f", i) for i in range(100)]
        rng = random.Random(16)
        expected = []
        for _, block in arrivals:
            if rng.random() < 0.3:
                expected.append(block)
            rng.random()  # 损坏
            rng.random()  # 额外时延
        events = self.replay(arrivals, forward=Link(loss=0.3), seed=8)
        self.assertEqual([e["block"] for e in events if e["event"] == "drop"], expected)
        burst = Link(burst=GilbertElliott())
        self.assertEqual(self.replay(arrivals, forward=burst, seed=8),
                         self.replay(arrivals, forward=burst, seed=8))

    def test_real_udp_burst_file_recovery(self):
        source = self.root / "source.bin"
        make_file(source, 16384)
        result = run_case(source, self.root / "transfer", forward=Link(burst=GilbertElliott()),
                          seed=8, rto=0.03)
        self.assertTrue(result["success"])
        self.assertGreater(result["f_dropped"], 0)
        self.assertEqual(source.read_bytes(), (self.root / "transfer/received.bin").read_bytes())

    def test_model_validation_and_cli(self):
        for p in [-0.01, 1.01, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                GilbertElliott(bad_loss=p)
        with self.assertRaises(ValueError):
            Link(loss=0.2, burst=GilbertElliott())
        args = ["channel.py", "--data-burst", "0.05", "0.2", "0", "0.5", "--ack-loss", "0.1"]
        with patch.object(sys, "argv", args), patch("channel.Channel") as proxy, redirect_stdout(io.StringIO()):
            proxy.return_value.stats = {}
            main()
            self.assertEqual(proxy.call_args.kwargs["forward"].burst, GilbertElliott())
            self.assertEqual(proxy.call_args.kwargs["backward"], Link(loss=0.1))
        with patch.object(sys, "argv", args + ["--data-loss", "0.1"]), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                main()
