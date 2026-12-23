"""验证接收端重复 START/DATA/FIN 去重、连续丢 ACK、.part 保护与自适应终态保留。"""
import hashlib
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest

from channel import Channel, Link
from experiment import make_file, run_case
from protocol import ACK, DATA, FIN, START, Packet
from receiver import Receiver
from sender import send_file


class ReceiverReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="rft-test-receiver-", dir=Path(__file__).parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def read_events(self, folder, name="receiver.jsonl"):
        return [json.loads(line) for line in (folder / name).read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_duplicate_start_data_fin_events_and_counters(self):
        source = self.root / "dup.bin"
        make_file(source, 3072)

        def fault(direction, packet, occurrence):
            if direction == "b" and packet.kind == ACK and packet.block in (0, 2, 4) and occurrence == 1:
                return {"drop": True}

        folder = self.root / "dup-case"
        result = run_case(source, folder, mode="reliable", rto=0.04, retries=8, fault=fault)
        self.assertTrue(result["success"])
        events = self.read_events(folder)
        dup_events = [e for e in events if e["event"] == "duplicate"]
        self.assertEqual([e["kind"] for e in dup_events], [START, DATA, FIN])
        writes = [e["block"] for e in events if e["event"] == "write"]
        self.assertEqual(writes, [1, 2, 3])
        recv_result = events[-1]
        self.assertEqual(recv_result["duplicate_start"], 1)
        self.assertEqual(recv_result["duplicate_data"], 1)
        self.assertEqual(recv_result["duplicate_fin"], 1)
        self.assertEqual(recv_result["duplicates"], 3)

    def test_all_final_acks_lost_separates_file_complete_from_sender_failure(self):
        source = self.root / "fin-lost.bin"
        make_file(source, 2048)

        def fault(direction, packet, occurrence):
            if direction == "b" and packet.kind == ACK and packet.block == 3:
                return {"drop": True}

        folder = self.root / "fin-lost"
        result = run_case(source, folder, mode="reliable", rto=0.03, retries=3, fault=fault)
        self.assertTrue(result["file_complete"])
        self.assertFalse(result["sender_success"])
        self.assertFalse(result["success"])
        self.assertTrue((folder / "received.bin").exists())
        self.assertFalse((folder / "received.bin.part").exists())
        self.assertEqual(result["source_md5"], result["received_md5"])
        recv_result = self.read_events(folder)[-1]
        self.assertEqual(recv_result["duplicate_fin"], 3)
        self.assertEqual(recv_result["received_md5"], result["source_md5"])

    def test_incomplete_part_never_published_on_abort_or_bad_fin(self):
        # 场景 1：中途数据全丢导致发送端失败，最终文件不发布
        source = self.root / "abort.bin"
        make_file(source, 3072)

        def drop_block2(direction, packet, occurrence):
            if direction == "f" and packet.kind == DATA and packet.block == 2:
                return {"drop": True}

        abort_dir = self.root / "abort"
        result = run_case(source, abort_dir, mode="reliable", rto=0.03, retries=2, fault=drop_block2)
        self.assertFalse(result["file_complete"])
        self.assertFalse(result["success"])
        self.assertFalse((abort_dir / "received.bin").exists())

        # 场景 2：FIN MD5 错误，.part 绝不发布且记录明确失败原因
        bad_out = self.root / "bad-fin.bin"
        recv = Receiver(bad_out, ("127.0.0.1", 0), log=self.root / "bad-fin.jsonl")
        self.addCleanup(recv.sock.close)
        self.addCleanup(recv.events.close)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer_sock:
            peer_sock.bind(("127.0.0.1", 0))
            peer = peer_sock.getsockname()
            meta = json.dumps(dict(size=4, block_size=1024, rto=0.1, retries=2)).encode()
            recv.process(Packet(START, 12, 0, meta).encode(), peer)
            self.addCleanup(recv.file.close)
            recv.process(Packet(DATA, 12, 1, b"test").encode(), peer)
            recv.process(Packet(FIN, 12, 2, hashlib.md5(b"nope").hexdigest().encode()).encode(), peer)
        self.assertFalse(recv.stats["success"])
        self.assertFalse(bad_out.exists())
        self.assertTrue(Path(str(bad_out) + ".part").exists())
        self.assertEqual(recv.stats["error"], "FIN 长度或 MD5 校验失败")

    def test_consecutive_ack_drops_and_delayed_old_copies(self):
        source = self.root / "consecutive.bin"
        make_file(source, 4096)

        def fault(direction, packet, occurrence):
            if direction == "b" and packet.kind == ACK and packet.block == 1 and occurrence <= 4:
                return {"drop": True}
            if direction == "f" and packet.kind == DATA and packet.block == 1 and occurrence == 1:
                return {"delay": 0.12}
            if direction == "f" and packet.kind == DATA and packet.block == 3 and occurrence == 1:
                return {"delay": 0.14}
            if direction == "b" and packet.kind == ACK and packet.block == 5 and occurrence <= 3:
                return {"drop": True}

        folder = self.root / "consecutive"
        result = run_case(source, folder, mode="reliable", rto=0.03, retries=12, fault=fault)
        self.assertTrue(result["success"])
        events = self.read_events(folder)
        writes = [e["block"] for e in events if e["event"] == "write"]
        self.assertEqual(writes, [1, 2, 3, 4])
        recv_result = events[-1]
        self.assertEqual(recv_result["written_blocks"], 4)
        self.assertEqual(recv_result["duplicate_fin"], 3)
        self.assertGreaterEqual(recv_result["duplicate_data"], 3)
        self.assertEqual(recv_result["received_md5"], result["source_md5"])

    def test_adaptive_backoff_linger_covers_fin_retransmission_window(self):
        source = self.root / "linger.bin"
        make_file(source, 1024)
        output = self.root / "linger-out.bin"
        recv_log = self.root / "linger-recv.jsonl"
        recv = Receiver(output, ("127.0.0.1", 0), log=recv_log, idle_timeout=15)

        def drop_first_four_fin_acks(direction, packet, occurrence):
            if direction == "b" and packet.kind == ACK and packet.block == 2 and occurrence <= 4:
                return {"drop": True}

        proxy = Channel(recv.address, ("127.0.0.1", 0), forward=Link(), backward=Link(), fault=drop_first_four_fin_acks)
        # 接收端自然运行，不主动提前调用 stop
        recv_thread = threading.Thread(target=recv.run)
        proxy_thread = threading.Thread(target=proxy.run)
        recv_thread.start()
        proxy_thread.start()
        try:
            sent = send_file(
                source, proxy.address, rto=0.02, retries=5,
                adaptive_rto=True, min_rto=0.02, max_rto=0.08, backoff=2.0,
                log=self.root / "linger-send.jsonl",
            )
            self.assertTrue(sent["success"], sent)
        finally:
            proxy.stop.set()
            proxy_thread.join(3)
            recv.stop.set()
            recv_thread.join(3)
        self.assertAlmostEqual(recv.stats["linger_seconds"], 2.48, places=2)
        self.assertEqual(recv.stats["duplicate_fin"], 4)
        self.assertEqual(recv.stats["received_md5"], sent["source_md5"])
        self.assertEqual(source.read_bytes(), output.read_bytes())


if __name__ == "__main__":
    unittest.main()
