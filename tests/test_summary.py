"""检查文件完整率、确认成功率与失败耗时的统计口径。"""
import csv
from pathlib import Path
import tempfile
import unittest

from summarize import summarize


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rft-test-summary-", dir=Path(__file__).parent)
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def summarize_rows(self, rows):
        with (self.folder / "raw.csv").open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        return summarize(self.folder)

    def row(self, mode="reliable", success=True, complete=True, seconds=2):
        return dict(scenario="baseline", mode=mode, case=mode, success=success,
                    file_complete=complete, bytes_equal=complete, source_md5="same",
                    received_md5="same" if complete else "different", file_bytes=10,
                    received_bytes=10 if complete else 5, elapsed_seconds=seconds,
                    retransmissions=0, retransmitted_bytes=0, ack_wait_seconds=1,
                    goodput_bytes_per_second=5 if success else 0,
                    error="" if success else "最终确认超时")

    def test_complete_file_with_failed_confirmation_is_counted_separately(self):
        groups = self.summarize_rows([self.row(mode="raw"), self.row(),
                                     self.row(success=False, seconds=10)])
        reliable = next(row for row in groups if row["mode"] == "reliable")
        self.assertEqual(reliable["complete_rate"], 1)
        self.assertEqual(reliable["success_rate"], 0.5)
        self.assertEqual(reliable["success_seconds_mean"], 2)
        self.assertEqual(reliable["success_seconds_min"], 2)
        self.assertEqual(reliable["failure_seconds_mean"], 10)
        with (self.folder / "failures.csv").open(encoding="utf-8-sig", newline="") as file:
            failures = list(csv.DictReader(file))
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["error"], "最终确认超时")

    def test_partial_experiment_with_only_one_mode_can_be_summarized(self):
        groups = self.summarize_rows([self.row(success=False, complete=False, seconds=10)])
        self.assertEqual(groups[0]["complete_rate"], 0)
        self.assertEqual(groups[0]["success_seconds_mean"], "")
        self.assertTrue((self.folder / "completeness.svg").exists())

    def test_historical_csv_uses_saved_file_checks(self):
        rows = [self.row(mode="raw"), self.row(success=False)]
        for row in rows:
            del row["file_complete"]
        groups = self.summarize_rows(rows)
        reliable = next(row for row in groups if row["mode"] == "reliable")
        self.assertEqual(reliable["complete_rate"], 1)
        self.assertEqual(reliable["success_rate"], 0)

    def test_multi_strategy_rto_summary_and_goodput_chart(self):
        rows = []
        for mode, secs, retries in [
            ("rto_100ms", 1.2, 6),
            ("rto_500ms", 3.5, 4),
            ("rto_1000ms", 6.0, 4),
            ("adaptive_rto", 0.9, 2),
        ]:
            r = self.row(mode=mode, success=True, complete=True, seconds=secs)
            r["file_bytes"] = 65536
            r["sent_bytes"] = 67000 + retries * 1048
            r["ack_bytes"] = 1600
            r["retransmissions"] = retries
            r["retransmitted_bytes"] = retries * 1048
            r["goodput_bytes_per_second"] = 65536 / secs
            r["rtt_samples"] = 60
            r["rtt_mean_seconds"] = 0.015
            rows.append(r)
        groups = self.summarize_rows(rows)
        self.assertEqual(len(groups), 4)
        self.assertTrue((self.folder / "goodput.svg").exists())
        svg = (self.folder / "completeness.svg").read_text(encoding="utf-8")
        self.assertNotIn("未采集", svg)
        for label in ("RTO 100ms", "RTO 500ms", "RTO 1000ms", "自适应 RTO"):
            self.assertIn(label, svg)
        md = (self.folder / "summary.md").read_text(encoding="utf-8")
        self.assertIn("有效吞吐、开销比例与停等空闲占比", md)
        self.assertIn("goodput.svg", md)

    def test_incomplete_group_leaves_overhead_ratio_blank_and_renders_dash(self):
        r_new = self.row(mode="reliable", success=False, complete=False, seconds=0.43)
        r_new.update(
            scenario="extreme_loss100_retry3",
            file_bytes=8192,
            sent_bytes=336,
            ack_bytes=0,
            total_wire_bytes=336,
            overhead_ratio="",
        )
        r_legacy = dict(r_new, case="extreme_loss100_retry3_legacy", overhead_ratio=-0.958984375)
        groups = self.summarize_rows([r_new, r_legacy])
        self.assertEqual(groups[0]["total_wire_bytes_mean"], 336)
        self.assertEqual(groups[0]["overhead_ratio_mean"], "")
        md = (self.folder / "summary.md").read_text(encoding="utf-8")
        self.assertIn("| 336 | — |", md)
        self.assertNotIn("-95.90%", md)

    def test_mixed_complete_and_incomplete_group_averages_complete_overhead_only(self):
        r_ok = self.row(mode="reliable", success=True, complete=True, seconds=1.0)
        r_ok.update(
            file_bytes=1000,
            sent_bytes=1100,
            ack_bytes=100,
            total_wire_bytes=1200,
            overhead_ratio=0.2,
        )
        r_fail = self.row(mode="reliable", success=False, complete=False, seconds=0.4)
        r_fail.update(
            case="reliable_2",
            file_bytes=1000,
            sent_bytes=100,
            ack_bytes=0,
            total_wire_bytes=100,
            overhead_ratio="",
        )
        groups = self.summarize_rows([r_ok, r_fail])
        self.assertEqual(groups[0]["complete_rate"], 0.5)
        self.assertEqual(groups[0]["total_wire_bytes_mean"], 650.0)
        self.assertAlmostEqual(groups[0]["overhead_ratio_mean"], 0.2)
        md = (self.folder / "summary.md").read_text(encoding="utf-8")
        self.assertIn("20.00%", md)

    def test_legacy_logs_missing_new_metrics_render_uncollected(self):
        r = self.row(mode="reliable", success=True, complete=True, seconds=1.0)
        groups = self.summarize_rows([r])
        self.assertEqual(groups[0]["f_loss_rate_mean"], "")
        self.assertFalse((self.folder / "rtt-rto.svg").exists())
        md = (self.folder / "summary.md").read_text(encoding="utf-8")
        self.assertIn("弱网实测丢包、连丢、乱序与 RTT 分位", md)
        self.assertIn("未采集", md)
        self.assertNotIn("各轮实际丢包与最长连丢明细", md)

    def test_burst_metrics_per_round_table_and_rtt_rto_svg(self):
        import json

        r = self.row(mode="reliable", success=True, complete=True, seconds=1.2)
        r.update(
            scenario="burst_loss_10",
            repeat=1,
            seed=20261001,
            case="burst_loss_10_reliable_1",
            forward_loss_model="burst",
            forward_target_loss_rate=0.1,
            f_loss_rate=0.125,
            f_max_loss_streak=3,
            f_reorder_rate=0.05,
            b_loss_rate=0.0,
            b_reorder_rate=0.0,
            rtt_samples=3,
            rtt_mean_seconds=0.015,
            rtt_p50_seconds=0.012,
            rtt_p95_seconds=0.025,
            rtt_p99_seconds=0.030,
        )
        case_dir = self.folder / r["case"]
        case_dir.mkdir()
        events = [
            {"event": "ack", "block": 0, "attempt": 0, "rtt": 0.010, "rto": 0.050},
            {"event": "ack", "block": 1, "attempt": 1, "rtt": None, "rto": 0.100},
            {"event": "ack", "block": 2, "attempt": 0, "rtt": 0.015, "rto": 0.080},
            {"event": "ack", "block": 3, "attempt": 0, "rtt": 0.020, "rto": 0.075},
        ]
        (case_dir / "sender.jsonl").write_text(
            "\n".join(json.dumps(e) for e in events) + "\n", encoding="utf-8"
        )
        self.summarize_rows([r])
        md = (self.folder / "summary.md").read_text(encoding="utf-8")
        self.assertIn("各轮实际丢包与最长连丢明细", md)
        self.assertIn("12.50%", md)
        self.assertIn("12.00 / 25.00 / 30.00", md)
        self.assertIn("rtt-rto.svg", md)
        svg = (self.folder / "rtt-rto.svg").read_text(encoding="utf-8")
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("</svg>", svg)
