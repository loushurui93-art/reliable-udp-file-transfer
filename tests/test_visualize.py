"""验证 P2 本地 JSONL 可视化工具的日志发现、事件合并与 HTTP API。"""
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.visualize import create_server, discover_runs, load_run_events


class VisualizeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rft-test-vis-", dir=Path(__file__).parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run_dir = self.root / "case-a"
        self.run_dir.mkdir()
        (self.run_dir / "sender.jsonl").write_text(
            "\n".join([
                json.dumps({"time": 10.00, "event": "send", "block": 1, "kind": 2, "attempt": 0}),
                json.dumps({"time": 10.05, "event": "ack", "block": 1, "attempt": 0, "rtt": 0.012, "rto": 0.05}),
            ]) + "\n", encoding="utf-8"
        )
        (self.run_dir / "channel.jsonl").write_text(
            json.dumps({"time": 10.01, "event": "forward", "block": 1, "direction": "f", "reordered": True}) + "\n",
            encoding="utf-8",
        )
        (self.run_dir / "receiver.jsonl").write_text(
            json.dumps({"time": 10.02, "event": "write", "block": 1, "bytes": 1024}) + "\n",
            encoding="utf-8",
        )

    def test_discover_runs_finds_jsonl_directories(self):
        runs = discover_runs(self.root)
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["path"], "case-a")
        self.assertEqual(set(runs[0]["logs"]), {"sender.jsonl", "channel.jsonl", "receiver.jsonl"})

    def test_load_run_events_merges_and_extracts_rtt_series(self):
        payload = load_run_events(self.run_dir)
        self.assertEqual(len(payload["events"]), 4)
        self.assertEqual([e["source"] for e in payload["events"]], ["sender", "channel", "receiver", "sender"])
        self.assertEqual(payload["events"][0]["t_ms"], 0.0)
        self.assertEqual(payload["summary"]["reordered"], 1)
        self.assertEqual(len(payload["rtt_rto_series"]), 1)
        self.assertAlmostEqual(payload["rtt_rto_series"][0]["rtt_ms"], 12.0)

    def test_http_endpoints_and_path_traversal_guard(self):
        server = create_server(self.root, port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/") as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("JSONL 回放与实时监控", resp.read().decode("utf-8"))
            with urlopen(f"http://127.0.0.1:{port}/api/runs") as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["runs"][0]["path"], "case-a")
            with urlopen(f"http://127.0.0.1:{port}/api/events?run=case-a") as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(data["events"]), 4)
            with self.assertRaises(HTTPError) as ctx:
                urlopen(f"http://127.0.0.1:{port}/api/events?run=../../etc")
            self.assertEqual(ctx.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)


if __name__ == "__main__":
    unittest.main()
