"""本机 UDP 对照。两组共用同一代理实现和日志，仅替换 16 ms 内的空闲等待。"""
import argparse
import json
import math
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import experiment
from channel import Channel, Link


class OriginalWait(Channel):
    @staticmethod
    def _wait_short(remaining):
        time.sleep(0)


def measure(source, folder, mode, proxy):
    with patch.object(experiment, "Channel", proxy):
        cpu = time.process_time()
        start = time.perf_counter()
        result = experiment.run_case(source, folder, mode=mode, forward=Link(delay=0.01),
                                     backward=Link(delay=0.01), interval=0, seed=8)
        wall = time.perf_counter() - start
        cpu = time.process_time() - cpu
    with (folder / "channel.jsonl").open(encoding="utf-8") as stream:
        events = (json.loads(line) for line in stream)
        errors = sorted(abs(e["actual_delay"] - e["target_delay"]) * 1000
                        for e in events if e["event"] == "forward")
    return dict(cpu_s=round(cpu, 6), wall_s=round(wall, 6), forwarded=len(errors),
                p95_ms=round(errors[math.ceil(0.95 * len(errors)) - 1], 3) if errors else None,
                file_complete=result["file_complete"], success=result["success"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=6, help="每种策略的轮数，交替先后顺序")
    parser.add_argument("--out", type=Path, help="可选 JSON 报告路径，须为新文件")
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("至少运行 1 轮")
    report = dict(os=platform.system(), python=platform.python_version(), seed=8, delay_ms=10,
                  block_bytes=1024, interval_s=0, rounds=args.rounds, cases={})
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        for name, mode, size in [("fixed", "reliable", 16384), ("dense", "raw", 262144)]:
            source = root / "source.bin"
            experiment.make_file(source, size)
            runs = {"before": [], "after": []}
            report["cases"][name] = dict(mode=mode, file_bytes=size, runs=runs)
            for i in range(args.rounds):
                order = [("before", OriginalWait), ("after", Channel)]
                for label, proxy in order[::-1] if i % 2 else order:
                    runs[label].append(measure(source, root / f"{name}-{i}-{label}", mode, proxy))
            for label, rows in runs.items():
                averages = {key: round(statistics.mean(r[key] for r in rows), 6)
                            if all(r[key] is not None for r in rows) else None
                            for key in ("cpu_s", "wall_s", "p95_ms")}
                print(name, label, averages, "完整", sum(r["file_complete"] for r in rows), "/", len(rows))
    if args.out:
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return 0 if all(row["success"] for case in report["cases"].values()
                    for rows in case["runs"].values() for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
