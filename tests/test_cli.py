"""验证三个独立进程的命令行入口，而不只验证线程内调用。"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


class CliTests(unittest.TestCase):
    def test_three_process_transfer(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="rft-test-cli-", dir=root / "tests") as temp:
            temp = Path(temp)
            source, output = temp / "source.bin", temp / "output.bin"
            source.write_bytes(bytes(range(256)) * 8)
            processes = []
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            options = dict(cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           text=True, encoding="utf-8", env=env,
                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                receiver = subprocess.Popen([sys.executable, "receiver.py", str(output),
                                              "--bind", "127.0.0.1:0", "--log", str(temp / "receiver.jsonl")], **options)
                processes.append(receiver)
                line = receiver.stdout.readline()
                port = re.search(r"'127.0.0.1', (\d+)", line)
                self.assertIsNotNone(port, line)
                channel = subprocess.Popen([sys.executable, "channel.py", "--bind", "127.0.0.1:0",
                                             "--receiver", f"127.0.0.1:{port[1]}", "--log", str(temp / "channel.jsonl")], **options)
                processes.append(channel)
                line = channel.stdout.readline()
                port = re.search(r"'127.0.0.1', (\d+)", line)
                self.assertIsNotNone(port, line)
                sent = subprocess.run([sys.executable, "sender.py", str(source), "--to", f"127.0.0.1:{port[1]}",
                                       "--rto", "0.03", "--retries", "3", "--log", str(temp / "sender.jsonl")],
                                      timeout=10, **options)
                self.assertEqual(sent.returncode, 0, sent.stderr + sent.stdout)
                self.assertTrue(json.loads(sent.stdout)["success"])
                receiver_output, receiver_error = receiver.communicate(timeout=6)
                self.assertEqual(receiver.returncode, 0, receiver_error)
                self.assertTrue(json.loads(receiver_output)["success"])
                self.assertEqual(source.read_bytes(), output.read_bytes())
            finally:
                for process in reversed(processes):
                    if process.poll() is None:
                        process.terminate()
                    process.communicate(timeout=5)

    def test_demo_evidence_timeline_highlights_retransmission_and_dedup(self):
        import demo
        from experiment import make_file, run_case
        from protocol import ACK, DATA

        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="rft-test-demo-", dir=root / "tests") as temp:
            temp = Path(temp)
            source = temp / "source.bin"
            make_file(source, 2048)

            def fault(direction, packet, occurrence):
                if direction == "b" and packet.kind == ACK and packet.block == 2 and occurrence == 1:
                    return {"drop": True}
                if direction == "f" and packet.kind == DATA and packet.block == 2 and occurrence == 2:
                    return {"drop": True}

            folder = temp / "reliable"
            result = run_case(source, folder, mode="reliable", rto=0.05, retries=8, fault=fault)
            self.assertTrue(result["success"])
            evidence = demo.format_retransmission_evidence(folder)
            self.assertIn("块 2", evidence)
            self.assertIn("重传", evidence)
            self.assertIn("写盘 1 次", evidence)
            self.assertIn("去重补发 ACK 1 次", evidence)
            self.assertIn("Karn", evidence)

    def test_demo_evidence_timeline_reads_expected_and_got_block_for_corrupt_and_stale_ack(self):
        import demo
        from experiment import make_file, run_case
        from protocol import ACK, DATA

        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(prefix="rft-test-demo-ack-", dir=root / "tests") as temp:
            temp = Path(temp)
            source = temp / "source.bin"
            make_file(source, 2048)

            def corrupt_ack(direction, packet, occurrence):
                if direction == "b" and packet.kind == ACK and packet.block == 1 and occurrence == 1:
                    return {"corrupt": True}

            corrupt_dir = temp / "corrupt"
            res_corrupt = run_case(source, corrupt_dir, mode="reliable", rto=0.05, retries=8, fault=corrupt_ack)
            self.assertTrue(res_corrupt["success"])
            ev_corrupt = demo.format_retransmission_evidence(corrupt_dir)
            self.assertIn("等待块 1 时丢弃损坏/无效 ACK", ev_corrupt)
            self.assertNotIn("None", ev_corrupt)
            self.assertIn("丢弃损坏 ACK", ev_corrupt)

            def late_ack(direction, packet, occurrence):
                if direction == "b" and packet.kind == ACK and packet.block == 1 and occurrence == 1:
                    return {"delay": 0.10}
                if direction == "f" and packet.kind == DATA and packet.block == 2 and occurrence == 1:
                    return {"delay": 0.15}

            stale_dir = temp / "stale"
            res_stale = run_case(source, stale_dir, mode="reliable", rto=0.05, retries=8, fault=late_ack)
            self.assertTrue(res_stale["success"])
            ev_stale = demo.format_retransmission_evidence(stale_dir, target_block=2)
            self.assertIn("等待块 2", ev_stale)
            self.assertIn("got_block=1", ev_stale)
            self.assertNotIn("None", ev_stale)
            self.assertIn("忽略迟到/过时 ACK", ev_stale)


if __name__ == "__main__":
    unittest.main()
