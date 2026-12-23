"""验证可选滑动窗口（Selective Repeat）模块及与停等协议的时延对比。"""
import json
from pathlib import Path
import tempfile
import unittest

from channel import GilbertElliott, Link
from experiment import make_file, run_case
from protocol import ACK, DATA
from sliding_window import run_window_case


class SlidingWindowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rft-test-win-", dir=Path(__file__).parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_boundary_sizes_for_window_1_4_8(self):
        for size in (0, 1, 1024, 1025, 16384):
            source = self.root / f"src-{size}.bin"
            make_file(source, size, seed=2026 + size)
            for win in (1, 4, 8):
                with self.subTest(size=size, window=win):
                    folder = self.root / f"s{size}-w{win}"
                    res = run_window_case(source, folder, window_size=win, rto=0.05, retries=8)
                    self.assertTrue(res["success"], res)
                    self.assertTrue(res["file_complete"])
                    self.assertEqual(res["window_size"], win)
                    self.assertEqual(res["source_md5"], res["received_md5"])

    def test_recovers_under_loss_corrupt_reorder_and_burst(self):
        source = self.root / "faulty.bin"
        make_file(source, 16384)
        res_comb = run_window_case(
            source, self.root / "combined", window_size=4,
            forward=Link(loss=0.1, corrupt=0.1, reorder=0.2, max_extra_delay=0.06),
            backward=Link(loss=0.1, corrupt=0.1, reorder=0.2, max_extra_delay=0.06),
            seed=42, rto=0.06, retries=20,
        )
        self.assertTrue(res_comb["success"], res_comb)
        self.assertTrue(res_comb["file_complete"])
        res_burst = run_window_case(
            source, self.root / "burst", window_size=8,
            forward=Link(burst=GilbertElliott()),
            seed=8, rto=0.05, retries=20,
        )
        self.assertTrue(res_burst["success"], res_burst)
        self.assertGreater(res_burst["f_dropped"], 0)

    def test_window_8_significantly_faster_than_stop_and_wait_with_delay(self):
        source = self.root / "delay.bin"
        make_file(source, 32768)
        saw = run_case(
            source, self.root / "saw", mode="reliable",
            forward=Link(delay=0.02), backward=Link(delay=0.02),
            rto=0.5, retries=10,
        )
        win8 = run_window_case(
            source, self.root / "win8", window_size=8,
            forward=Link(delay=0.02), backward=Link(delay=0.02),
            rto=0.5, retries=10,
        )
        self.assertTrue(saw["success"])
        self.assertTrue(win8["success"])
        self.assertLess(win8["elapsed_seconds"], saw["elapsed_seconds"] * 0.45)

    def test_out_of_order_buffering_and_duplicate_write_once(self):
        source = self.root / "ooo.bin"
        make_file(source, 4096)

        def fault(direction, packet, occurrence):
            if direction == "f" and packet.kind == DATA and packet.block == 1 and occurrence == 1:
                return {"delay": 0.08}
            if direction == "b" and packet.kind == ACK and packet.block == 2 and occurrence == 1:
                return {"drop": True}

        folder = self.root / "ooo"
        res = run_window_case(source, folder, window_size=4, rto=0.05, retries=10, fault=fault)
        self.assertTrue(res["success"], res)
        events = [json.loads(line) for line in (folder / "receiver.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        writes = [e["block"] for e in events if e["event"] == "write"]
        self.assertEqual(writes, [1, 2, 3, 4])
        self.assertTrue(any(e["event"] == "buffer" for e in events))
        self.assertGreaterEqual(events[-1]["duplicate_data"], 1)


if __name__ == "__main__":
    unittest.main()
