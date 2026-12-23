"""验证发送端超时诊断、块号关联、迟到 ACK 判定与 RTT 分位统计。"""
import json
from pathlib import Path
import tempfile
import unittest

from experiment import make_file, run_case
from protocol import ACK, DATA


class SenderDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rft-test-sender-", dir=Path(__file__).parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def read_events(self, folder, name="sender.jsonl"):
        return [json.loads(line) for line in (folder / name).read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_timeout_invalid_and_stale_ack_correlated_by_block(self):
        source = self.root / "source.bin"
        make_file(source, 2048)

        def fault(direction, packet, occurrence):
            if direction == "b" and packet.kind == ACK and packet.block == 1 and occurrence == 1:
                return {"corrupt": True}

        folder = self.root / "invalid-ack"
        result = run_case(source, folder, mode="reliable", rto=0.05, retries=8, fault=fault)
        self.assertTrue(result["success"])
        self.assertGreaterEqual(result["timeouts_with_invalid_ack"], 1)
        events = self.read_events(folder)
        invalid = [e for e in events if e["event"] == "invalid_ack"]
        self.assertTrue(invalid)
        self.assertEqual(invalid[0]["block"], 1)
        self.assertEqual(invalid[0]["expected_block"], 1)
        self.assertTrue(invalid[0]["reason"])
        timeouts = [e for e in events if e["event"] == "timeout" and e["block"] == 1]
        self.assertTrue(timeouts)
        self.assertEqual(timeouts[0]["attempt_invalid_acks"], 1)
        self.assertEqual(timeouts[0]["hint"], "invalid_ack_received")

    def test_late_ack_reproducible_and_not_misclassified_as_loss(self):
        source = self.root / "late.bin"
        make_file(source, 4096)

        def fault(direction, packet, occurrence):
            if direction == "b" and packet.kind == ACK and packet.block == 1 and occurrence == 1:
                return {"delay": 0.10}
            if direction == "f" and packet.kind == DATA and packet.block == 2 and occurrence == 1:
                return {"delay": 0.15}

        folder = self.root / "late-ack"
        result = run_case(source, folder, mode="reliable", rto=0.05, retries=10, fault=fault)
        self.assertTrue(result["success"])
        self.assertEqual(result["f_dropped"], 0)
        self.assertEqual(result["b_dropped"], 0)
        self.assertGreaterEqual(result["late_acks"], 1)
        self.assertGreaterEqual(result["spurious_timeout_blocks"], 1)
        self.assertIsNotNone(result["rtt_p50_seconds"])
        self.assertIsNotNone(result["rtt_p95_seconds"])
        self.assertIsNotNone(result["rtt_p99_seconds"])
        self.assertLessEqual(result["rtt_p50_seconds"], result["rtt_p95_seconds"])
        self.assertLessEqual(result["rtt_p95_seconds"], result["rtt_p99_seconds"])

        events = self.read_events(folder)
        block1_timeout = next(e for e in events if e["event"] == "timeout" and e["block"] == 1)
        self.assertEqual(block1_timeout["hint"], "no_reply_before_rto")
        stale = [e for e in events if e["event"] == "stale_ack" and e["expected_block"] == 2 and e["got_block"] == 1]
        self.assertTrue(stale)
        self.assertTrue(stale[0]["late_ack"])
        self.assertTrue(stale[0]["matched_timeout"])
        retry_acks = [e for e in events if e["event"] == "ack" and e["attempt"] > 0]
        self.assertTrue(retry_acks)
        self.assertTrue(all(e["rtt"] is None for e in retry_acks))

    def test_adaptive_min_rto_variants_record_per_block_rto_and_percentiles(self):
        source = self.root / "minrto.bin"
        make_file(source, 4096)
        for min_rto in (0.05, 0.10, 0.15, 0.20):
            with self.subTest(min_rto=min_rto):
                folder = self.root / f"min-{int(min_rto * 1000)}"
                result = run_case(
                    source, folder, mode="reliable", rto=0.5, retries=8,
                    adaptive_rto=True, min_rto=min_rto, max_rto=2.0,
                )
                self.assertTrue(result["success"])
                self.assertGreaterEqual(result["final_rto_seconds"], min_rto)
                self.assertIsNotNone(result["rtt_p50_seconds"])
                self.assertIsNotNone(result["rtt_p95_seconds"])
                self.assertIsNotNone(result["rtt_p99_seconds"])
                acks = [e for e in self.read_events(folder) if e["event"] == "ack"]
                self.assertTrue(acks)
                self.assertTrue(all("rto" in e and e["rto"] is not None for e in acks))


if __name__ == "__main__":
    unittest.main()
