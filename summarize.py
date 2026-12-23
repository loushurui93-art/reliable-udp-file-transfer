"""仅用标准库生成汇总 CSV、Markdown 和可缩放 SVG 图表。"""
import argparse
from collections import defaultdict
import csv
from html import escape
import json
from pathlib import Path
import statistics


MODE_STYLE = {
    "raw": ("#cc7137", "裸 UDP"),
    "reliable": ("#2868a9", "可靠协议"),
    "fixed": ("#2868a9", "固定 RTO"),
    "adaptive": ("#2e8b57", "自适应 RTO"),
    "rto_100ms": ("#cc7137", "RTO 100ms"),
    "rto_500ms": ("#2868a9", "RTO 500ms"),
    "rto_1000ms": ("#7b4ea3", "RTO 1000ms"),
    "adaptive_rto": ("#2e8b57", "自适应 RTO"),
    "fixed_500ms": ("#2868a9", "固定 500ms"),
    "adaptive_min50ms": ("#2e8b57", "自适应 min50ms"),
    "adaptive_min100ms": ("#008080", "自适应 min100ms"),
    "adaptive_min150ms": ("#cc7137", "自适应 min150ms"),
    "adaptive_min200ms": ("#7b4ea3", "自适应 min200ms"),
    "stop_and_wait": ("#2868a9", "停等 (SAW)"),
    "window_1": ("#cc7137", "滑动窗口 W=1"),
    "window_4": ("#008080", "滑动窗口 W=4"),
    "window_8": ("#2e8b57", "滑动窗口 W=8"),
    "block_512B": ("#cc7137", "分块 512B"),
    "block_1024B": ("#2868a9", "分块 1024B"),
}
PALETTE = ["#cc7137", "#2868a9", "#2e8b57", "#7b4ea3", "#c0392b", "#008080"]


def chart(path, groups, field, title, unit):
    names = list(dict.fromkeys(row["scenario"] for row in groups))
    distinct_modes = list(dict.fromkeys(row["mode"] for row in groups))
    is_pair = set(distinct_modes).issubset({"raw", "reliable"})
    modes = ["raw", "reliable"] if is_pair else distinct_modes
    row_step = max(58, 22 + len(modes) * 22)
    height = 95 + len(names) * row_step
    width, left, plot_width = 1120, 210, 720
    maximum = max((float(row[field]) for row in groups if row[field] != ""), default=1) or 1
    if field == "complete_rate":
        maximum = 1
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<g font-family="Arial,Microsoft YaHei,sans-serif" fill="#172033">',
             f'<text x="20" y="30" font-size="20">{escape(title)}</text>']
    legend_x = max(360, width - 20 - len(modes) * 135)
    for idx, mode in enumerate(modes):
        color, label = MODE_STYLE.get(mode, (PALETTE[idx % len(PALETTE)], mode))
        parts.append(f'<rect x="{legend_x}" y="15" width="14" height="14" fill="{color}"/>')
        parts.append(f'<text x="{legend_x + 20}" y="28" font-size="13">{escape(label)}</text>')
        legend_x += 135
    for tick in range(5):
        x = left + tick * plot_width / 4
        parts.append(f'<path d="M{x} 60 V{height-35}" stroke="#e1e5ea"/>')
        parts.append(f'<text x="{x}" y="55" text-anchor="middle" font-size="11">{maximum*tick/4:.2f}</text>')
    for i, name in enumerate(names):
        y = 85 + i * row_step
        parts.append(f'<text x="195" y="{y+8}" text-anchor="end" font-size="13">{escape(name)}</text>')
        for j, mode in enumerate(modes):
            row = next((r for r in groups if r["scenario"] == name and r["mode"] == mode), None)
            if row is None:
                parts.append(f'<text x="{left}" y="{y+1+j*22}" font-size="11">未采集</text>')
                continue
            value = float(row[field]) if row[field] != "" else 0.0
            bar = value / maximum * plot_width
            yy = y - 12 + j * 22
            color, _ = MODE_STYLE.get(mode, (PALETTE[j % len(PALETTE)], mode))
            opacity = ' fill-opacity="0.45"' if (field == "observed_seconds_mean" and float(row["complete_rate"]) == 0.0) else ""
            parts.append(f'<rect x="{left}" y="{yy}" width="{bar:.2f}" height="17" fill="{color}"{opacity}/>')
            if field == "complete_rate":
                label = f"{value:.0%}"
            elif field == "observed_seconds_mean" and float(row["complete_rate"]) < 1.0:
                label = f"{value:.3f} (完整 {row['completed']}/{row['rounds']})"
            else:
                label = f"{value:.3f}"
            parts.append(f'<text x="{left+bar+7:.2f}" y="{yy+13}" font-size="11">{escape(label)}</text>')
    parts.append(f'<text x="{left}" y="{height-10}" font-size="12">{escape(unit)}</text></g></svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def _safe_float(row, key, default=0.0):
    val = row.get(key, "")
    return float(val) if val not in ("", None) else default


def _mean_present(entries, key):
    vals = [float(r[key]) for r in entries if r.get(key) not in ("", None)]
    return statistics.mean(vals) if vals else ""


def _max_present(entries, key):
    vals = [float(r[key]) for r in entries if r.get(key) not in ("", None)]
    return int(max(vals)) if vals else ""


def _fmt_metric(has_col, val, fmt):
    if not has_col:
        return "未采集"
    if val in ("", None):
        return "—"
    return fmt(val)


def _read_ack_trace(sender_log):
    path = Path(sender_log)
    if not path.exists():
        return []
    points = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("event") == "ack" and (event.get("rto") is not None or event.get("rtt") is not None):
            block = event.get("block")
            if block is None:
                continue
            rto_ms = float(event["rto"]) * 1000.0 if event.get("rto") is not None else None
            rtt_ms = float(event["rtt"]) * 1000.0 if event.get("rtt") is not None else None
            points.append((int(block), rto_ms, rtt_ms, int(event.get("attempt", 0))))
    return points


def rtt_rto_chart(folder, rows):
    """基于各轮 sender.jsonl 绘制代表性 RTT / RTO 随块号变化曲线（遵循 Karn 规则）。"""
    folder = Path(folder)
    candidates = {}
    for row in rows:
        if row.get("mode") == "raw" or not row.get("case"):
            continue
        key = (row["scenario"], row["mode"])
        if key in candidates:
            continue
        trace = _read_ack_trace(folder / row["case"] / "sender.jsonl")
        if trace:
            candidates[key] = (row, trace)
    if not candidates:
        return False

    by_scenario = defaultdict(list)
    for (scenario, mode), item in candidates.items():
        by_scenario[scenario].append((mode, item[0], item[1]))

    multi_strategy = any(
        mode in ("adaptive_rto", "fixed", "adaptive", "fixed_500ms")
        or mode.startswith(("rto_", "adaptive_min", "window_"))
        for _, mode in candidates
    )
    selected = []
    if multi_strategy:
        best_scenario = max(
            by_scenario.keys(),
            key=lambda sc: (len(by_scenario[sc]), any("delay" in sc or "loss" in sc or "combined" in sc for _ in [0])),
        )
        for mode, row, trace in by_scenario[best_scenario][:5]:
            label = MODE_STYLE.get(mode, (None, mode))[1]
            selected.append((f"{best_scenario} / {label}", mode, trace))
    else:
        ordered = sorted(
            candidates.items(),
            key=lambda kv: (
                not any(pt[2] is None for pt in kv[1][1]),
                not (_safe_float(kv[1][0], "retransmissions") > 0),
            ),
        )
        for (scenario, mode), (row, trace) in ordered[:5]:
            label = MODE_STYLE.get(mode, (None, mode))[1]
            selected.append((f"{scenario} / {label}", mode, trace))

    all_blocks = [pt[0] for _, _, tr in selected for pt in tr]
    all_ms = [v for _, _, tr in selected for pt in tr for v in (pt[1], pt[2]) if v is not None]
    if not all_blocks or not all_ms:
        return False

    width, height = 1120, 420
    left, right, top, bottom = 75, 40, 72, 62
    plot_w = width - left - right
    plot_h = height - top - bottom
    min_b, max_b = min(all_blocks), max(all_blocks)
    span_b = max(1, max_b - min_b)
    max_ms = max(10.0, max(all_ms) * 1.12)

    def x_pos(b):
        return left + (b - min_b) / span_b * plot_w

    def y_pos(ms):
        return top + plot_h - (ms / max_ms) * plot_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g font-family="Arial,Microsoft YaHei,sans-serif" fill="#172033">',
        '<text x="20" y="30" font-size="20">逐块 RTT 与 RTO 变化曲线（代表轮次）</text>',
        '<text x="20" y="52" font-size="12" fill="#526074">实线=RTO(ms)，空心圆点=无歧义首传 RTT(ms)；重传块 rtt=null（Karn 规则）仅在横轴标短竖线</text>',
    ]
    for tick in range(5):
        val = max_ms * tick / 4
        y = y_pos(val)
        parts.append(f'<path d="M{left} {y:.2f} H{width-right}" stroke="#e5e9f0"/>')
        parts.append(f'<text x="{left-10}" y="{y+4:.2f}" text-anchor="end" font-size="11">{val:.0f}</text>')
    x_ticks = sorted({min_b, max_b, *(min_b + round(span_b * k / 4) for k in range(1, 4))})
    for b in x_ticks:
        x = x_pos(b)
        parts.append(f'<path d="M{x:.2f} {top} V{top+plot_h}" stroke="#f1f4f8"/>')
        parts.append(f'<text x="{x:.2f}" y="{top+plot_h+18}" text-anchor="middle" font-size="11">{b}</text>')
    parts.append(f'<path d="M{left} {top} V{top+plot_h} H{width-right}" fill="none" stroke="#9aa5b5"/>')
    parts.append(f'<text x="{left+plot_w/2:.1f}" y="{height-18}" text-anchor="middle" font-size="12">块号（含 START=0、DATA、FIN）</text>')
    parts.append(f'<text x="18" y="{top+plot_h/2:.1f}" transform="rotate(-90 18 {top+plot_h/2:.1f})" text-anchor="middle" font-size="12">时延 / 超时 (ms)</text>')

    legend_step = 195 if len(selected) >= 5 else 230
    legend_x = max(left, width - right - len(selected) * legend_step)
    for idx, (label, mode, trace) in enumerate(selected):
        color = MODE_STYLE.get(mode, (PALETTE[idx % len(PALETTE)], mode))[0]
        if idx >= len(MODE_STYLE) or mode not in MODE_STYLE or any(m == mode for j, (_, m, _) in enumerate(selected) if j < idx):
            color = PALETTE[idx % len(PALETTE)]
        rto_pts = [(x_pos(b), y_pos(rto_ms)) for b, rto_ms, _, _ in trace if rto_ms is not None]
        if len(rto_pts) >= 2:
            d = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in rto_pts)
            parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.2"/>')
        elif len(rto_pts) == 1:
            x, y = rto_pts[0]
            parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.5" fill="{color}"/>')
        rtt_pts = [(x_pos(b), y_pos(rtt_ms)) for b, _, rtt_ms, _ in trace if rtt_ms is not None]
        if len(rtt_pts) >= 2:
            d = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in rtt_pts)
            parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.2" stroke-dasharray="4 3" stroke-opacity="0.75"/>')
        for x, y in rtt_pts:
            parts.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.6" fill="white" stroke="{color}" stroke-width="1.3"/>')
        for b, _, rtt_ms, _ in trace:
            if rtt_ms is None:
                xk = x_pos(b)
                parts.append(f'<path d="M{xk:.2f} {top+plot_h-6} V{top+plot_h}" stroke="{color}" stroke-width="1.6"/>')
        lx = max(left, legend_x + idx * legend_step)
        parts.append(f'<line x1="{lx}" y1="30" x2="{lx+14}" y2="30" stroke="{color}" stroke-width="2.5"/>')
        short_label = label if len(selected) < 5 else label.split(" / ", 1)[-1]
        parts.append(f'<text x="{lx+18}" y="34" font-size="11">{escape(short_label)}</text>')
    parts.append('</g></svg>')
    (folder / "rtt-rto.svg").write_text("\n".join(parts), encoding="utf-8")
    return True


def summarize(folder):
    folder = Path(folder)
    with (folder / "raw.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    has_col = lambda k: any(k in r for r in rows)
    buckets = defaultdict(list)
    for row in rows:
        # 兼容旧实验：用已保存的文件检查项计算完整性，不拿 ACK 成功代替。
        if "file_complete" not in row:
            row["file_complete"] = str(row["bytes_equal"] == "True"
                                       and row["source_md5"] == row["received_md5"]
                                       and int(row["file_bytes"]) == int(row["received_bytes"]))
        buckets[(row["scenario"], row["mode"])].append(row)
    groups = []
    for (scenario, mode), entries in buckets.items():
        successful = [r for r in entries if r["success"] == "True"]
        completed = [r for r in entries if r["file_complete"] == "True"]
        elapsed = [float(r["elapsed_seconds"]) for r in entries]
        success_times = [float(r["elapsed_seconds"]) for r in successful]
        failure_times = [float(r["elapsed_seconds"]) for r in entries if r["success"] != "True"]
        ack_wait_ratios = [
            (_safe_float(r, "ack_wait_ratio") if "ack_wait_ratio" in r and r["ack_wait_ratio"] != ""
             else (float(r["ack_wait_seconds"]) / float(r["elapsed_seconds"]) if float(r["elapsed_seconds"]) > 0 else 0.0))
            for r in entries
        ]
        wire_bytes = [
            (_safe_float(r, "total_wire_bytes") if "total_wire_bytes" in r and r["total_wire_bytes"] != ""
             else _safe_float(r, "sent_bytes") + _safe_float(r, "ack_bytes"))
            for r in entries
        ]
        overhead_ratios = []
        for r, wb in zip(entries, wire_bytes):
            if r["file_complete"] != "True":
                continue
            if "overhead_ratio" in r:
                if r["overhead_ratio"] != "":
                    overhead_ratios.append(float(r["overhead_ratio"]))
            else:
                file_bytes = float(r["file_bytes"])
                overhead_ratios.append((wb - file_bytes) / file_bytes if file_bytes > 0 else 0.0)
        rtt_vals = [float(r["rtt_mean_seconds"]) * 1000.0 for r in entries
                    if r.get("rtt_samples") not in ("", None, "0") and _safe_float(r, "rtt_samples") > 0]
        rtt_p50_mean = _mean_present(entries, "rtt_p50_seconds")
        rtt_p95_mean = _mean_present(entries, "rtt_p95_seconds")
        rtt_p99_mean = _mean_present(entries, "rtt_p99_seconds")
        model_vals = [r["forward_loss_model"] for r in entries if r.get("forward_loss_model") not in ("", None)]
        goodput_success = statistics.mean(float(r["goodput_bytes_per_second"]) for r in successful) if successful else ""
        groups.append(dict(scenario=scenario, mode=mode, rounds=len(entries),
                           completed=len(completed), complete_rate=len(completed)/len(entries),
                           successful=len(successful), success_rate=len(successful)/len(entries),
                           observed_seconds_mean=statistics.mean(elapsed),
                           observed_seconds_min=min(elapsed), observed_seconds_max=max(elapsed),
                           success_seconds_mean=statistics.mean(success_times) if success_times else "",
                           success_seconds_min=min(success_times) if success_times else "",
                           success_seconds_max=max(success_times) if success_times else "",
                           failure_seconds_mean=statistics.mean(failure_times) if failure_times else "",
                           failure_seconds_min=min(failure_times) if failure_times else "",
                           failure_seconds_max=max(failure_times) if failure_times else "",
                           retransmissions_mean=statistics.mean(float(r["retransmissions"]) for r in entries),
                           retransmitted_bytes_mean=statistics.mean(float(r["retransmitted_bytes"]) for r in entries),
                           ack_wait_seconds_mean=statistics.mean(float(r["ack_wait_seconds"]) for r in entries),
                           ack_wait_ratio_mean=statistics.mean(ack_wait_ratios),
                           total_wire_bytes_mean=statistics.mean(wire_bytes),
                           overhead_ratio_mean=statistics.mean(overhead_ratios) if overhead_ratios else "",
                           rtt_mean_ms=statistics.mean(rtt_vals) if rtt_vals else "",
                           rtt_p50_ms=rtt_p50_mean * 1000.0 if rtt_p50_mean != "" else "",
                           rtt_p95_ms=rtt_p95_mean * 1000.0 if rtt_p95_mean != "" else "",
                           rtt_p99_ms=rtt_p99_mean * 1000.0 if rtt_p99_mean != "" else "",
                           forward_loss_model=model_vals[0] if model_vals else "",
                           forward_target_loss_rate=_mean_present(entries, "forward_target_loss_rate"),
                           f_loss_rate_mean=_mean_present(entries, "f_loss_rate"),
                           f_max_loss_streak_max=_max_present(entries, "f_max_loss_streak"),
                           f_reorder_rate_mean=_mean_present(entries, "f_reorder_rate"),
                           b_loss_rate_mean=_mean_present(entries, "b_loss_rate"),
                           b_max_loss_streak_max=_max_present(entries, "b_max_loss_streak"),
                           b_reorder_rate_mean=_mean_present(entries, "b_reorder_rate"),
                           late_acks_mean=_mean_present(entries, "late_acks"),
                           spurious_timeout_blocks_mean=_mean_present(entries, "spurious_timeout_blocks"),
                           goodput_success_mean=goodput_success,
                           goodput_kibps_mean=(goodput_success / 1024.0) if goodput_success != "" else 0.0))
    if not groups:
        raise ValueError("raw.csv 没有数据")
    for group in groups:
        entries = buckets[(group["scenario"], group["mode"])]
        for metric in ("retransmissions", "retransmitted_bytes", "ack_wait_seconds"):
            values = [float(row[metric]) for row in entries]
            group[metric + "_min"] = min(values)
            group[metric + "_max"] = max(values)
    with (folder / "summary.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(groups[0]))
        writer.writeheader()
        writer.writerows(groups)
    failure_fields = ["scenario", "mode", "case", "file_complete", "elapsed_seconds", "error"]
    with (folder / "failures.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=failure_fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            if row["success"] != "True":
                failure = dict(row)
                if not failure.get("error"):
                    failure["error"] = ("接收文件未通过完整性检查" if row["file_complete"] != "True"
                                        else "文件完整但流程未成功；查看逐轮日志")
                writer.writerow(failure)
    chart(folder / "completeness.svg", groups, "complete_rate", "文件完整率", "长度、MD5、逐字节比较全部通过的轮数 / 总轮数；流程成功率另见 summary.csv")
    chart(folder / "duration.svg", groups, "observed_seconds_mean", "每轮观测时长（含失败轮次，浅色为完整率 0%）", "秒；裸 UDP 的短耗时不表示完整文件成功传输，成功传输均值见 summary.csv")
    chart(folder / "retries.svg", groups, "retransmissions_mean", "平均重传次数", "次；包括 START、DATA 和 FIN 的重传")
    chart(folder / "ack-wait.svg", groups, "ack_wait_seconds_mean", "平均等待确认时间", "秒；包括超时前的等待，裸 UDP 不等待 ACK")
    chart(folder / "goodput.svg", groups, "goodput_kibps_mean", "成功传输有效吞吐（Goodput）", "KiB/s；仅统计文件完整且流程成功的轮次，未成功组记为 0")
    lines = ["# 实测结果汇总", "", "数据由真实本机 UDP 收发自动生成；这是有限轮次实验，不是任意网络条件下的可靠性保证。", "",
             "| 条件 | 方案 | 文件完整轮数 | 流程成功轮数 | 成功传输均值/s | 观测时长范围/s | 平均重传次数 | 平均重传字节 | 平均等待ACK/s |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for row in groups:
        success_time = f"{row['success_seconds_mean']:.3f}" if row["success_seconds_mean"] != "" else "—"
        lines.append(f"| {row['scenario']} | {row['mode']} | {row['completed']}/{row['rounds']} | "
                     f"{row['successful']}/{row['rounds']} | {success_time} | "
                     f"{row['observed_seconds_min']:.3f}–{row['observed_seconds_max']:.3f} | {row['retransmissions_mean']:.2f} | "
                     f"{row['retransmitted_bytes_mean']:.0f} | {row['ack_wait_seconds_mean']:.3f} |")
    lines += ["", "## 有效吞吐、开销比例与停等空闲占比", "",
              "| 条件 | 方案 | 有效吞吐(KiB/s) | 总应用层字节均值 | 额外流量开销比 | ACK等待占比 | 无歧义RTT均值(ms) |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for row in groups:
        gp = f"{row['goodput_kibps_mean']:.2f}" if row["goodput_success_mean"] != "" else "—"
        overhead_text = f"{row['overhead_ratio_mean']:.2%}" if row["overhead_ratio_mean"] != "" else "—"
        rtt_text = f"{row['rtt_mean_ms']:.2f}" if row["rtt_mean_ms"] != "" else "—"
        lines.append(f"| {row['scenario']} | {row['mode']} | {gp} | "
                     f"{row['total_wire_bytes_mean']:.0f} | {overhead_text} | "
                     f"{row['ack_wait_ratio_mean']:.1%} | {rtt_text} |")
    lines += ["", "## 弱网实测丢包、连丢、乱序与 RTT 分位", "",
              "| 条件 | 方案 | 丢包模型 | 目标丢包率 | 数据实测丢包率 | 数据最长连丢 | 数据实际乱序率 | ACK实测丢包率 | ACK实际乱序率 | RTT P50/P95/P99(ms) |",
              "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    has_any_rtt_q = any(has_col(k) for k in ("rtt_p50_seconds", "rtt_p95_seconds", "rtt_p99_seconds"))
    for row in groups:
        model_text = _fmt_metric(has_col("forward_loss_model"), row["forward_loss_model"], str)
        target_text = _fmt_metric(has_col("forward_target_loss_rate"), row["forward_target_loss_rate"], lambda v: f"{v:.1%}")
        floss_text = _fmt_metric(has_col("f_loss_rate"), row["f_loss_rate_mean"], lambda v: f"{v:.2%}")
        fstreak_text = _fmt_metric(has_col("f_max_loss_streak"), row["f_max_loss_streak_max"], str)
        freord_text = _fmt_metric(has_col("f_reorder_rate"), row["f_reorder_rate_mean"], lambda v: f"{v:.2%}")
        bloss_text = _fmt_metric(has_col("b_loss_rate"), row["b_loss_rate_mean"], lambda v: f"{v:.2%}")
        breord_text = _fmt_metric(has_col("b_reorder_rate"), row["b_reorder_rate_mean"], lambda v: f"{v:.2%}")
        if not has_any_rtt_q:
            rtt_q_text = "未采集"
        elif row["rtt_p50_ms"] == "" and row["rtt_p95_ms"] == "" and row["rtt_p99_ms"] == "":
            rtt_q_text = "—"
        else:
            p50_s = f"{row['rtt_p50_ms']:.2f}" if row["rtt_p50_ms"] != "" else "—"
            p95_s = f"{row['rtt_p95_ms']:.2f}" if row["rtt_p95_ms"] != "" else "—"
            p99_s = f"{row['rtt_p99_ms']:.2f}" if row["rtt_p99_ms"] != "" else "—"
            rtt_q_text = f"{p50_s} / {p95_s} / {p99_s}"
        lines.append(f"| {row['scenario']} | {row['mode']} | {model_text} | {target_text} | "
                     f"{floss_text} | {fstreak_text} | {freord_text} | {bloss_text} | {breord_text} | {rtt_q_text} |")
    if has_col("f_loss_rate"):
        lines += ["", "## 各轮实际丢包与最长连丢明细", "",
                  "| 条件 | 轮次 | 方案 | 种子 | 丢包模型 | 目标丢包率 | 数据实测丢包率 | 数据最长连丢 | 数据实际乱序率 | 文件完整 | 重传次数 |",
                  "|---|---:|---|---:|---|---:|---:|---:|---:|---|---:|"]
        for r in rows:
            m_text = _fmt_metric(has_col("forward_loss_model"), r.get("forward_loss_model", ""), str)
            t_text = _fmt_metric(has_col("forward_target_loss_rate"),
                                 float(r["forward_target_loss_rate"]) if r.get("forward_target_loss_rate") not in ("", None) else "",
                                 lambda v: f"{v:.1%}")
            fl_text = _fmt_metric(True, float(r["f_loss_rate"]) if r.get("f_loss_rate") not in ("", None) else "", lambda v: f"{v:.2%}")
            fs_text = _fmt_metric(has_col("f_max_loss_streak"), r.get("f_max_loss_streak", ""), str)
            fr_text = _fmt_metric(has_col("f_reorder_rate"),
                                  float(r["f_reorder_rate"]) if r.get("f_reorder_rate") not in ("", None) else "",
                                  lambda v: f"{v:.2%}")
            lines.append(f"| {r['scenario']} | {r.get('repeat', '—')} | {r['mode']} | {r.get('seed', '—')} | "
                         f"{m_text} | {t_text} | {fl_text} | {fs_text} | {fr_text} | {r['file_complete']} | {r['retransmissions']} |")
    if has_col("late_acks") or has_col("spurious_timeout_blocks"):
        lines += ["", "## 发送端迟到 ACK 与疑似早超时统计", "",
                  "| 条件 | 方案 | 迟到 ACK 均值 | 疑似早超时块数均值 |",
                  "|---|---|---:|---:|"]
        for row in groups:
            late_s = _fmt_metric(has_col("late_acks"), row["late_acks_mean"], lambda v: f"{v:.2f}")
            sp_s = _fmt_metric(has_col("spurious_timeout_blocks"), row["spurious_timeout_blocks_mean"], lambda v: f"{v:.2f}")
            lines.append(f"| {row['scenario']} | {row['mode']} | {late_s} | {sp_s} |")
    has_rtt_svg = rtt_rto_chart(folder, rows)
    lines += ["", "## 口径", "", "- 文件完整与流程成功分别统计：最终 ACK 全丢时，文件可能完整但发送流程失败。",
              "- 本汇总仅面向本机模拟代理实验；双机真实 Wi-Fi 结果由 `lan.py` 在独立目录单独汇总，二者不混算。",
              "- 历史旧日志缺失的新增指标统一标为 `未采集`；新日志中分母为零或无无歧义 RTT 样本时记为 `—`。",
              "- `success_seconds_mean/min/max` 只含流程成功轮次；没有成功轮次时留空。",
              "- `failure_seconds_mean/min/max` 单独统计失败停止时间；逐轮耗时与原因见 [failures.csv](failures.csv)。",
              "- 重传次数、重传字节和 ACK 等待时间均保存均值、最小值与最大值。",
              "- 观测时长包括失败轮次，不能把失败的裸 UDP 耗时当作完整传输性能。",
              "- 总应用层字节包括首包/重传的 24 字节应用层头、负载以及接收端返回的 ACK 报文，不含 UDP/IP 头；额外流量开销比 = (总应用层字节 - 文件字节) / 文件字节，仅统计文件完整交付的轮次（未完成轮次留空，整组无完整交付时记为 `—`）。",
              "- 相同种子固定代理的随机决策流，但协议发送次数不同，逐包故障不必相同；操作系统调度也会影响时延。",
              "- raw.csv 是逐轮原始指标；每轮目录的 JSONL 保存实际收发、注入故障、超时与写入事件。", "",
              "## 图表", "", "![文件完整率](completeness.svg)", "", "![观测时长](duration.svg)", "",
              "![有效吞吐](goodput.svg)", "", "![重传](retries.svg)", "", "![等待](ack-wait.svg)"]
    if has_rtt_svg:
        lines += ["", "![RTT 与 RTO 变化曲线](rtt-rto.svg)"]
    (folder / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    summarize(parser.parse_args().folder)
