# 发送端超时诊断与自适应最低 RTO 对照验证

> 对应团队分工 Issue #3 中**李锦业**负责的 P0（`sender.py` 超时诊断按块关联、迟到 ACK 复现）与 P1（固定 RTO 500 ms 与自适应最低 RTO 50/100/150/200 ms 对照、RTT 分位统计与默认值评估）。

## 1. 发送端超时诊断增强（`sender.py`）

在保留原有停等协议、命令行参数和 Karn 无歧义 RTT 采样规则（仅 `attempt == 0` 采样 RTT 并更新 `SRTT/RTTVAR`）的前提下，新增以下字段与诊断关联：

- **`invalid_ack`**：关联 `block` / `expected_block` / `attempt` / `reason`（解码失败原因）。
- **`stale_ack`**：同时记录 `expected_block`、`got_kind`、`got_block`、`got_session_match`、`late_ack` 与 `matched_timeout`；当收到同会话、空负载且 `got_block < expected_block` 的旧 ACK 且该块曾超时时，记为迟到确认并计入 `late_acks` 与 `spurious_timeout_blocks`。
- **`timeout`**：按当次尝试记录 `attempt_invalid_acks`、`attempt_stale_acks`、`attempt_icmp_unreachable` 与 `hint`（`invalid_ack_received` / `stale_ack_received` / `icmp_unreachable` / `no_reply_before_rto`），**不把每次超时直接等同于丢包**。
- **`ack`**：增加 `srtt` / `rttvar` 变化记录（保留逐块 `rto`）。
- **RTT 分位**：在 `result` 中直接输出无歧义样本的 `rtt_p50_seconds`、`rtt_p95_seconds`、`rtt_p99_seconds`（升序最近秩）。

## 2. 零丢包迟到 ACK 可复现日志

完整证据已归档至 `results/20261223-rto-min-compare/late-ack-repro/`（测试函数见 `tests/test_sender.py::test_late_ack_reproducible_and_not_misclassified_as_loss`）。

- 条件：4096 B 文件、`rto=0.05s`、`retries=10`、**零丢包**（`f_dropped=0`, `b_dropped=0`）；定点延迟块 1 首次 `ACK(1)` 100 ms、延迟块 2 首次 `DATA(2)` 150 ms。
- 实测汇总：`late_acks=1`、`spurious_timeout_blocks=1`、`timeouts_with_stale_ack=1`、文件完整交付。

```jsonl
{"time": 51641.8175431, "event": "timeout", "block": 1, "expected_block": 1, "attempt": 0, "rto": 0.05, "attempt_invalid_acks": 0, "attempt_stale_acks": 0, "attempt_icmp_unreachable": 0, "hint": "no_reply_before_rto"}
{"time": 51641.8186879, "event": "ack", "block": 1, "seq": 1, "attempt": 1, "rtt": null, "srtt": null, "rttvar": null, "rto": 0.05}
{"time": 51641.8606013, "event": "stale_ack", "block": 2, "expected_block": 2, "got_kind": 3, "got_block": 1, "got_session_match": true, "late_ack": true, "matched_timeout": true, "attempt": 0}
{"time": 51641.8797187, "event": "timeout", "block": 2, "expected_block": 2, "attempt": 0, "rto": 0.05, "attempt_invalid_acks": 0, "attempt_stale_acks": 1, "attempt_icmp_unreachable": 0, "hint": "stale_ack_received"}
```

## 3. 105 轮 RTO 最低下限对照实验（`results/20261223-rto-min-compare/`）

复现命令：

```powershell
python experiment.py --suite rto-min --repeats 3 --size 65536 --out results/20261223-rto-min-compare
python -m unittest discover -s tests -p "test_sender.py" -v
```

全部 7 场景 × 5 策略 × 3 轮 = **105 轮全部 `complete=True success=True`**。核心均值如下（完整数据与 `rtt-rto.svg` 见 [summary.md](../results/20261223-rto-min-compare/summary.md)）：

| 场景 | 策略 | 成功均值/s | 平均重传 | 有效吞吐(KiB/s) | RTT P50/P95/P99 (ms) |
|---|---|---:|---:|---:|---:|
| `data_loss_10` | `fixed_500ms` | 2.311 | 4.33 | 27.95 | 0.49 / 1.15 / 4.31 |
| `data_loss_10` | `adaptive_min50ms` | 0.361 | 4.33 | 177.93 | 0.57 / 1.10 / 3.18 |
| `data_loss_10` | `adaptive_min100ms` | 0.599 | 4.33 | 107.24 | 0.47 / 1.30 / 3.51 |
| `data_loss_10` | `adaptive_min150ms` | 0.831 | 4.33 | 77.48 | 0.57 / 1.21 / 3.27 |
| `data_loss_10` | `adaptive_min200ms` | 1.071 | 4.33 | 60.21 | 0.56 / 1.29 / 3.32 |
| `data_loss_30` | `fixed_500ms` | 10.629 | 20.67 | 6.37 | 0.58 / 1.34 / 3.36 |
| `data_loss_30` | `adaptive_min50ms` | 3.515 | 20.67 | 27.81 | 0.41 / 1.96 / 4.12 |
| `data_loss_30` | `adaptive_min100ms` | 5.695 | 20.67 | 15.34 | 0.49 / 1.58 / 3.52 |
| `data_loss_30` | `adaptive_min150ms` | 7.675 | 20.67 | 10.57 | 0.51 / 1.69 / 6.69 |
| `data_loss_30` | `adaptive_min200ms` | 9.490 | 20.67 | 8.14 | 0.51 / 1.86 / 4.25 |
| `burst_loss_20` | `fixed_500ms` | 5.203 | 10.00 | 14.71 | 0.52 / 1.80 / 3.07 |
| `burst_loss_20` | `adaptive_min50ms` | 1.307 | 10.00 | 68.69 | 0.64 / 1.26 / 2.92 |
| `burst_loss_20` | `adaptive_min100ms` | 2.409 | 10.00 | 39.83 | 0.49 / 1.20 / 3.74 |
| `burst_loss_20` | `adaptive_min150ms` | 3.539 | 10.00 | 26.73 | 0.55 / 1.63 / 2.58 |
| `burst_loss_20` | `adaptive_min200ms` | 4.647 | 10.00 | 20.72 | 0.60 / 1.39 / 2.68 |
| `delay_50ms` | 五策略 | 6.695–6.714 | 0.00 | 9.53–9.56 | ~101.0 / ~103 / ~108 |
| `reorder` | `fixed_500ms` | 9.634 | 11.00 | 6.76 | 0.77 / 418.57 / 471.77 |
| `reorder` | `adaptive_min150ms` | 8.103 | 13.00 | 8.90 | 0.85 / 311.52 / 429.37 |
| `combined` | `fixed_500ms` | 25.730 | 40.33 | 2.50 | 0.73 / 397.53 / 461.74 |
| `combined` | `adaptive_min50ms` | 40.097 | 44.00 | 1.77 | 0.63 / 530.56 / 751.93 |
| `combined` | `adaptive_min200ms` | 50.136 | 36.67 | 1.30 | 0.82 / 556.80 / 856.16 |

## 4. 默认值结论

- 在纯丢包（独立 10%/30%、突发 20%）场景下，五种策略重传次数完全相同，而 `adaptive_min50ms` 凭借低 RTT 快速重传，耗时比 `fixed_500ms` 缩短 **67%～84%**，有效吞吐提升 **3.9×～6.4×**。
- 在固定时延（`delay_50ms`）下，五种策略均稳定在理论值 ~6.70 s、0 重传。
- 在高抖动综合弱网（`combined`）下，自适应指数退避会将 `base_rto` 抬升至 `max_rto=2.0s` 附近，导致总耗时高于固定 `500ms`。
- **结论**：保留默认固定 **`--rto 0.5`** 以维持历史兼容性与强综合弱网下的稳定上界；在低 RTT、以丢包为主的局域网/回环场景推荐显式启用 **`--adaptive-rto --min-rto 0.05`**。
