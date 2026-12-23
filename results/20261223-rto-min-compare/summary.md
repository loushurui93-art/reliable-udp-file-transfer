# 实测结果汇总

数据由真实本机 UDP 收发自动生成；这是有限轮次实验，不是任意网络条件下的可靠性保证。

| 条件 | 方案 | 文件完整轮数 | 流程成功轮数 | 成功传输均值/s | 观测时长范围/s | 平均重传次数 | 平均重传字节 | 平均等待ACK/s |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | fixed_500ms | 3/3 | 3/3 | 0.096 | 0.094–0.098 | 0.00 | 0 | 0.033 |
| baseline | adaptive_min50ms | 3/3 | 3/3 | 0.097 | 0.094–0.103 | 0.00 | 0 | 0.045 |
| baseline | adaptive_min100ms | 3/3 | 3/3 | 0.097 | 0.094–0.099 | 0.00 | 0 | 0.040 |
| baseline | adaptive_min150ms | 3/3 | 3/3 | 0.096 | 0.094–0.098 | 0.00 | 0 | 0.042 |
| baseline | adaptive_min200ms | 3/3 | 3/3 | 0.097 | 0.095–0.099 | 0.00 | 0 | 0.038 |
| data_loss_10 | fixed_500ms | 3/3 | 3/3 | 2.311 | 2.143–2.637 | 4.33 | 4541 | 2.256 |
| data_loss_10 | adaptive_min50ms | 3/3 | 3/3 | 0.361 | 0.328–0.382 | 4.33 | 4541 | 0.310 |
| data_loss_10 | adaptive_min100ms | 3/3 | 3/3 | 0.599 | 0.546–0.627 | 4.33 | 4541 | 0.538 |
| data_loss_10 | adaptive_min150ms | 3/3 | 3/3 | 0.831 | 0.741–0.886 | 4.33 | 4541 | 0.779 |
| data_loss_10 | adaptive_min200ms | 3/3 | 3/3 | 1.071 | 0.941–1.138 | 4.33 | 4541 | 1.022 |
| data_loss_30 | fixed_500ms | 3/3 | 3/3 | 10.629 | 7.742–13.871 | 20.67 | 21659 | 10.574 |
| data_loss_30 | adaptive_min50ms | 3/3 | 3/3 | 3.515 | 1.549–7.060 | 20.67 | 21659 | 3.455 |
| data_loss_30 | adaptive_min100ms | 3/3 | 3/3 | 5.695 | 2.863–10.591 | 20.67 | 21659 | 5.639 |
| data_loss_30 | adaptive_min150ms | 3/3 | 3/3 | 7.675 | 4.237–13.379 | 20.67 | 21659 | 7.618 |
| data_loss_30 | adaptive_min200ms | 3/3 | 3/3 | 9.490 | 5.652–15.728 | 20.67 | 21659 | 9.425 |
| burst_loss_20 | fixed_500ms | 3/3 | 3/3 | 5.203 | 2.660–7.257 | 10.00 | 10149 | 5.148 |
| burst_loss_20 | adaptive_min50ms | 3/3 | 3/3 | 1.307 | 0.492–1.935 | 10.00 | 10149 | 1.244 |
| burst_loss_20 | adaptive_min100ms | 3/3 | 3/3 | 2.409 | 0.810–3.605 | 10.00 | 10149 | 2.338 |
| burst_loss_20 | adaptive_min150ms | 3/3 | 3/3 | 3.539 | 1.219–5.302 | 10.00 | 10149 | 3.480 |
| burst_loss_20 | adaptive_min200ms | 3/3 | 3/3 | 4.647 | 1.556–7.006 | 10.00 | 10149 | 4.586 |
| delay_50ms | fixed_500ms | 3/3 | 3/3 | 6.710 | 6.705–6.720 | 0.00 | 0 | 6.702 |
| delay_50ms | adaptive_min50ms | 3/3 | 3/3 | 6.702 | 6.693–6.713 | 0.00 | 0 | 6.693 |
| delay_50ms | adaptive_min100ms | 3/3 | 3/3 | 6.695 | 6.689–6.706 | 0.00 | 0 | 6.684 |
| delay_50ms | adaptive_min150ms | 3/3 | 3/3 | 6.697 | 6.675–6.720 | 0.00 | 0 | 6.688 |
| delay_50ms | adaptive_min200ms | 3/3 | 3/3 | 6.714 | 6.694–6.750 | 0.00 | 0 | 6.703 |
| reorder | fixed_500ms | 3/3 | 3/3 | 9.634 | 7.890–10.509 | 11.00 | 11528 | 9.594 |
| reorder | adaptive_min50ms | 3/3 | 3/3 | 8.246 | 5.202–11.954 | 13.33 | 13973 | 8.204 |
| reorder | adaptive_min100ms | 3/3 | 3/3 | 8.111 | 5.434–11.951 | 12.67 | 12613 | 8.071 |
| reorder | adaptive_min150ms | 3/3 | 3/3 | 8.103 | 5.128–11.955 | 13.00 | 13624 | 8.058 |
| reorder | adaptive_min200ms | 3/3 | 3/3 | 9.008 | 7.099–11.942 | 9.33 | 9781 | 8.965 |
| combined | fixed_500ms | 3/3 | 3/3 | 25.730 | 22.937–27.269 | 40.33 | 41939 | 25.686 |
| combined | adaptive_min50ms | 3/3 | 3/3 | 40.097 | 27.097–58.685 | 44.00 | 45120 | 40.045 |
| combined | adaptive_min100ms | 3/3 | 3/3 | 41.145 | 30.936–58.688 | 40.33 | 40947 | 41.100 |
| combined | adaptive_min150ms | 3/3 | 3/3 | 41.092 | 30.741–58.659 | 39.00 | 40211 | 41.046 |
| combined | adaptive_min200ms | 3/3 | 3/3 | 50.136 | 43.645–58.792 | 36.67 | 37435 | 50.084 |

## 有效吞吐、开销比例与停等空闲占比

| 条件 | 方案 | 有效吞吐(KiB/s) | 总应用层字节均值 | 额外流量开销比 | ACK等待占比 | 无歧义RTT均值(ms) |
|---|---|---:|---:|---:|---:|---:|
| baseline | fixed_500ms | 664.72 | 68798 | 4.98% | 34.4% | 0.48 |
| baseline | adaptive_min50ms | 657.77 | 68852 | 5.06% | 46.2% | 0.65 |
| baseline | adaptive_min100ms | 663.33 | 68852 | 5.06% | 42.1% | 0.58 |
| baseline | adaptive_min150ms | 668.50 | 68852 | 5.06% | 44.2% | 0.60 |
| baseline | adaptive_min200ms | 657.49 | 68852 | 5.06% | 39.4% | 0.54 |
| data_loss_10 | fixed_500ms | 27.95 | 73339 | 11.91% | 97.6% | 0.64 |
| data_loss_10 | adaptive_min50ms | 177.93 | 73393 | 11.99% | 85.9% | 0.65 |
| data_loss_10 | adaptive_min100ms | 107.24 | 73393 | 11.99% | 89.7% | 0.61 |
| data_loss_10 | adaptive_min150ms | 77.48 | 73393 | 11.99% | 93.6% | 0.68 |
| data_loss_10 | adaptive_min200ms | 60.21 | 73393 | 11.99% | 95.3% | 0.67 |
| data_loss_30 | fixed_500ms | 6.37 | 90457 | 38.03% | 99.5% | 0.68 |
| data_loss_30 | adaptive_min50ms | 27.81 | 90511 | 38.11% | 97.4% | 0.63 |
| data_loss_30 | adaptive_min100ms | 15.34 | 90511 | 38.11% | 98.7% | 0.63 |
| data_loss_30 | adaptive_min150ms | 10.57 | 90511 | 38.11% | 99.0% | 0.73 |
| data_loss_30 | adaptive_min200ms | 8.14 | 90511 | 38.11% | 99.2% | 0.69 |
| burst_loss_20 | fixed_500ms | 14.71 | 78947 | 20.46% | 98.7% | 0.69 |
| burst_loss_20 | adaptive_min50ms | 68.69 | 79001 | 20.55% | 94.3% | 0.73 |
| burst_loss_20 | adaptive_min100ms | 39.83 | 79001 | 20.55% | 96.0% | 0.62 |
| burst_loss_20 | adaptive_min150ms | 26.73 | 79001 | 20.55% | 97.4% | 0.69 |
| burst_loss_20 | adaptive_min200ms | 20.72 | 79001 | 20.55% | 97.9% | 0.67 |
| delay_50ms | fixed_500ms | 9.54 | 68798 | 4.98% | 99.9% | 101.49 |
| delay_50ms | adaptive_min50ms | 9.55 | 68852 | 5.06% | 99.9% | 101.35 |
| delay_50ms | adaptive_min100ms | 9.56 | 68852 | 5.06% | 99.8% | 101.22 |
| delay_50ms | adaptive_min150ms | 9.56 | 68852 | 5.06% | 99.9% | 101.28 |
| delay_50ms | adaptive_min200ms | 9.53 | 68852 | 5.06% | 99.8% | 101.50 |
| reorder | fixed_500ms | 6.76 | 80590 | 22.97% | 99.6% | 64.22 |
| reorder | adaptive_min50ms | 8.70 | 83145 | 26.87% | 99.4% | 74.23 |
| reorder | adaptive_min100ms | 8.78 | 81769 | 24.77% | 99.5% | 72.82 |
| reorder | adaptive_min150ms | 8.90 | 82788 | 26.32% | 99.4% | 62.62 |
| reorder | adaptive_min200ms | 7.46 | 78857 | 20.33% | 99.5% | 84.93 |
| combined | fixed_500ms | 2.50 | 111257 | 69.76% | 99.8% | 65.37 |
| combined | adaptive_min50ms | 1.77 | 114564 | 74.81% | 99.9% | 91.43 |
| combined | adaptive_min100ms | 1.68 | 110311 | 68.32% | 99.9% | 86.57 |
| combined | adaptive_min150ms | 1.69 | 109551 | 67.16% | 99.9% | 87.40 |
| combined | adaptive_min200ms | 1.30 | 106727 | 62.85% | 99.9% | 106.28 |

## 弱网实测丢包、连丢、乱序与 RTT 分位

| 条件 | 方案 | 丢包模型 | 目标丢包率 | 数据实测丢包率 | 数据最长连丢 | 数据实际乱序率 | ACK实测丢包率 | ACK实际乱序率 | RTT P50/P95/P99(ms) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | fixed_500ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 0.39 / 1.01 / 2.29 |
| baseline | adaptive_min50ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 0.49 / 1.35 / 4.44 |
| baseline | adaptive_min100ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 0.46 / 1.06 / 3.42 |
| baseline | adaptive_min150ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 0.49 / 1.16 / 3.43 |
| baseline | adaptive_min200ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 0.44 / 1.07 / 2.33 |
| data_loss_10 | fixed_500ms | iid | 10.0% | 6.16% | 2 | 0.00% | 0.00% | 0.00% | 0.49 / 1.15 / 4.31 |
| data_loss_10 | adaptive_min50ms | iid | 10.0% | 6.16% | 2 | 0.00% | 0.00% | 0.00% | 0.57 / 1.10 / 3.18 |
| data_loss_10 | adaptive_min100ms | iid | 10.0% | 6.16% | 2 | 0.00% | 0.00% | 0.00% | 0.47 / 1.30 / 3.51 |
| data_loss_10 | adaptive_min150ms | iid | 10.0% | 6.16% | 2 | 0.00% | 0.00% | 0.00% | 0.57 / 1.21 / 3.27 |
| data_loss_10 | adaptive_min200ms | iid | 10.0% | 6.16% | 2 | 0.00% | 0.00% | 0.00% | 0.56 / 1.29 / 3.32 |
| data_loss_30 | fixed_500ms | iid | 30.0% | 23.60% | 7 | 0.00% | 0.00% | 0.00% | 0.58 / 1.34 / 3.36 |
| data_loss_30 | adaptive_min50ms | iid | 30.0% | 23.60% | 7 | 0.00% | 0.00% | 0.00% | 0.41 / 1.96 / 4.12 |
| data_loss_30 | adaptive_min100ms | iid | 30.0% | 23.60% | 7 | 0.00% | 0.00% | 0.00% | 0.49 / 1.58 / 3.52 |
| data_loss_30 | adaptive_min150ms | iid | 30.0% | 23.60% | 7 | 0.00% | 0.00% | 0.00% | 0.51 / 1.69 / 6.69 |
| data_loss_30 | adaptive_min200ms | iid | 30.0% | 23.60% | 7 | 0.00% | 0.00% | 0.00% | 0.51 / 1.86 / 4.25 |
| burst_loss_20 | fixed_500ms | burst | 20.0% | 12.94% | 4 | 0.00% | 0.00% | 0.00% | 0.52 / 1.80 / 3.07 |
| burst_loss_20 | adaptive_min50ms | burst | 20.0% | 12.94% | 4 | 0.00% | 0.00% | 0.00% | 0.64 / 1.26 / 2.92 |
| burst_loss_20 | adaptive_min100ms | burst | 20.0% | 12.94% | 4 | 0.00% | 0.00% | 0.00% | 0.49 / 1.20 / 3.74 |
| burst_loss_20 | adaptive_min150ms | burst | 20.0% | 12.94% | 4 | 0.00% | 0.00% | 0.00% | 0.55 / 1.63 / 2.58 |
| burst_loss_20 | adaptive_min200ms | burst | 20.0% | 12.94% | 4 | 0.00% | 0.00% | 0.00% | 0.60 / 1.39 / 2.68 |
| delay_50ms | fixed_500ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 101.05 / 103.55 / 108.90 |
| delay_50ms | adaptive_min50ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 101.12 / 103.15 / 105.51 |
| delay_50ms | adaptive_min100ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 101.07 / 102.24 / 104.04 |
| delay_50ms | adaptive_min150ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 101.03 / 102.76 / 104.87 |
| delay_50ms | adaptive_min200ms | iid | 0.0% | 0.00% | 0 | 0.00% | 0.00% | 0.00% | 101.02 / 104.80 / 112.92 |
| reorder | fixed_500ms | iid | 0.0% | 0.00% | 0 | 7.35% | 0.00% | 9.94% | 0.77 / 418.57 / 471.77 |
| reorder | adaptive_min50ms | iid | 0.0% | 0.00% | 0 | 7.97% | 0.00% | 11.14% | 0.79 / 395.91 / 547.97 |
| reorder | adaptive_min100ms | iid | 0.0% | 0.00% | 0 | 8.37% | 0.00% | 11.22% | 0.84 / 376.84 / 602.05 |
| reorder | adaptive_min150ms | iid | 0.0% | 0.00% | 0 | 8.80% | 0.00% | 10.80% | 0.85 / 311.52 / 429.37 |
| reorder | adaptive_min200ms | iid | 0.0% | 0.00% | 0 | 5.85% | 0.00% | 8.89% | 0.83 / 479.47 / 552.08 |
| combined | fixed_500ms | iid | 10.0% | 10.21% | 2 | 5.62% | 9.03% | 5.02% | 0.73 / 397.53 / 461.74 |
| combined | adaptive_min50ms | iid | 10.0% | 10.14% | 2 | 7.60% | 9.57% | 4.68% | 0.63 / 530.56 / 751.93 |
| combined | adaptive_min100ms | iid | 10.0% | 10.38% | 2 | 6.44% | 9.93% | 3.33% | 0.71 / 509.44 / 730.77 |
| combined | adaptive_min150ms | iid | 10.0% | 10.47% | 2 | 5.49% | 9.68% | 3.77% | 0.83 / 510.10 / 730.98 |
| combined | adaptive_min200ms | iid | 10.0% | 10.64% | 2 | 2.51% | 9.53% | 1.69% | 0.82 / 556.80 / 856.16 |

## 各轮实际丢包与最长连丢明细

| 条件 | 轮次 | 方案 | 种子 | 丢包模型 | 目标丢包率 | 数据实测丢包率 | 数据最长连丢 | 数据实际乱序率 | 文件完整 | 重传次数 |
|---|---:|---|---:|---|---:|---:|---:|---:|---|---:|
| baseline | 1 | fixed_500ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 1 | adaptive_min50ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 1 | adaptive_min100ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 1 | adaptive_min150ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 1 | adaptive_min200ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 2 | adaptive_min50ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 2 | adaptive_min100ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 2 | adaptive_min150ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 2 | adaptive_min200ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 2 | fixed_500ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 3 | adaptive_min100ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 3 | adaptive_min150ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 3 | adaptive_min200ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 3 | fixed_500ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| baseline | 3 | adaptive_min50ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| data_loss_10 | 1 | fixed_500ms | 20261001 | iid | 10.0% | 5.71% | 1 | 0.00% | True | 4 |
| data_loss_10 | 1 | adaptive_min50ms | 20261001 | iid | 10.0% | 5.71% | 1 | 0.00% | True | 4 |
| data_loss_10 | 1 | adaptive_min100ms | 20261001 | iid | 10.0% | 5.71% | 1 | 0.00% | True | 4 |
| data_loss_10 | 1 | adaptive_min150ms | 20261001 | iid | 10.0% | 5.71% | 1 | 0.00% | True | 4 |
| data_loss_10 | 1 | adaptive_min200ms | 20261001 | iid | 10.0% | 5.71% | 1 | 0.00% | True | 4 |
| data_loss_10 | 2 | adaptive_min50ms | 20261002 | iid | 10.0% | 7.04% | 1 | 0.00% | True | 5 |
| data_loss_10 | 2 | adaptive_min100ms | 20261002 | iid | 10.0% | 7.04% | 1 | 0.00% | True | 5 |
| data_loss_10 | 2 | adaptive_min150ms | 20261002 | iid | 10.0% | 7.04% | 1 | 0.00% | True | 5 |
| data_loss_10 | 2 | adaptive_min200ms | 20261002 | iid | 10.0% | 7.04% | 1 | 0.00% | True | 5 |
| data_loss_10 | 2 | fixed_500ms | 20261002 | iid | 10.0% | 7.04% | 1 | 0.00% | True | 5 |
| data_loss_10 | 3 | adaptive_min100ms | 20261003 | iid | 10.0% | 5.71% | 2 | 0.00% | True | 4 |
| data_loss_10 | 3 | adaptive_min150ms | 20261003 | iid | 10.0% | 5.71% | 2 | 0.00% | True | 4 |
| data_loss_10 | 3 | adaptive_min200ms | 20261003 | iid | 10.0% | 5.71% | 2 | 0.00% | True | 4 |
| data_loss_10 | 3 | fixed_500ms | 20261003 | iid | 10.0% | 5.71% | 2 | 0.00% | True | 4 |
| data_loss_10 | 3 | adaptive_min50ms | 20261003 | iid | 10.0% | 5.71% | 2 | 0.00% | True | 4 |
| data_loss_30 | 1 | fixed_500ms | 20261001 | iid | 30.0% | 18.52% | 2 | 0.00% | True | 15 |
| data_loss_30 | 1 | adaptive_min50ms | 20261001 | iid | 30.0% | 18.52% | 2 | 0.00% | True | 15 |
| data_loss_30 | 1 | adaptive_min100ms | 20261001 | iid | 30.0% | 18.52% | 2 | 0.00% | True | 15 |
| data_loss_30 | 1 | adaptive_min150ms | 20261001 | iid | 30.0% | 18.52% | 2 | 0.00% | True | 15 |
| data_loss_30 | 1 | adaptive_min200ms | 20261001 | iid | 30.0% | 18.52% | 2 | 0.00% | True | 15 |
| data_loss_30 | 2 | adaptive_min50ms | 20261002 | iid | 30.0% | 29.03% | 7 | 0.00% | True | 27 |
| data_loss_30 | 2 | adaptive_min100ms | 20261002 | iid | 30.0% | 29.03% | 7 | 0.00% | True | 27 |
| data_loss_30 | 2 | adaptive_min150ms | 20261002 | iid | 30.0% | 29.03% | 7 | 0.00% | True | 27 |
| data_loss_30 | 2 | adaptive_min200ms | 20261002 | iid | 30.0% | 29.03% | 7 | 0.00% | True | 27 |
| data_loss_30 | 2 | fixed_500ms | 20261002 | iid | 30.0% | 29.03% | 7 | 0.00% | True | 27 |
| data_loss_30 | 3 | adaptive_min100ms | 20261003 | iid | 30.0% | 23.26% | 3 | 0.00% | True | 20 |
| data_loss_30 | 3 | adaptive_min150ms | 20261003 | iid | 30.0% | 23.26% | 3 | 0.00% | True | 20 |
| data_loss_30 | 3 | adaptive_min200ms | 20261003 | iid | 30.0% | 23.26% | 3 | 0.00% | True | 20 |
| data_loss_30 | 3 | fixed_500ms | 20261003 | iid | 30.0% | 23.26% | 3 | 0.00% | True | 20 |
| data_loss_30 | 3 | adaptive_min50ms | 20261003 | iid | 30.0% | 23.26% | 3 | 0.00% | True | 20 |
| burst_loss_20 | 1 | fixed_500ms | 20261001 | burst | 20.0% | 14.29% | 3 | 0.00% | True | 11 |
| burst_loss_20 | 1 | adaptive_min50ms | 20261001 | burst | 20.0% | 14.29% | 3 | 0.00% | True | 11 |
| burst_loss_20 | 1 | adaptive_min100ms | 20261001 | burst | 20.0% | 14.29% | 3 | 0.00% | True | 11 |
| burst_loss_20 | 1 | adaptive_min150ms | 20261001 | burst | 20.0% | 14.29% | 3 | 0.00% | True | 11 |
| burst_loss_20 | 1 | adaptive_min200ms | 20261001 | burst | 20.0% | 14.29% | 3 | 0.00% | True | 11 |
| burst_loss_20 | 2 | adaptive_min50ms | 20261002 | burst | 20.0% | 17.50% | 4 | 0.00% | True | 14 |
| burst_loss_20 | 2 | adaptive_min100ms | 20261002 | burst | 20.0% | 17.50% | 4 | 0.00% | True | 14 |
| burst_loss_20 | 2 | adaptive_min150ms | 20261002 | burst | 20.0% | 17.50% | 4 | 0.00% | True | 14 |
| burst_loss_20 | 2 | adaptive_min200ms | 20261002 | burst | 20.0% | 17.50% | 4 | 0.00% | True | 14 |
| burst_loss_20 | 2 | fixed_500ms | 20261002 | burst | 20.0% | 17.50% | 4 | 0.00% | True | 14 |
| burst_loss_20 | 3 | adaptive_min100ms | 20261003 | burst | 20.0% | 7.04% | 2 | 0.00% | True | 5 |
| burst_loss_20 | 3 | adaptive_min150ms | 20261003 | burst | 20.0% | 7.04% | 2 | 0.00% | True | 5 |
| burst_loss_20 | 3 | adaptive_min200ms | 20261003 | burst | 20.0% | 7.04% | 2 | 0.00% | True | 5 |
| burst_loss_20 | 3 | fixed_500ms | 20261003 | burst | 20.0% | 7.04% | 2 | 0.00% | True | 5 |
| burst_loss_20 | 3 | adaptive_min50ms | 20261003 | burst | 20.0% | 7.04% | 2 | 0.00% | True | 5 |
| delay_50ms | 1 | fixed_500ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 1 | adaptive_min50ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 1 | adaptive_min100ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 1 | adaptive_min150ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 1 | adaptive_min200ms | 20261001 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 2 | adaptive_min50ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 2 | adaptive_min100ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 2 | adaptive_min150ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 2 | adaptive_min200ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 2 | fixed_500ms | 20261002 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 3 | adaptive_min100ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 3 | adaptive_min150ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 3 | adaptive_min200ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 3 | fixed_500ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| delay_50ms | 3 | adaptive_min50ms | 20261003 | iid | 0.0% | 0.00% | 0 | 0.00% | True | 0 |
| reorder | 1 | fixed_500ms | 20261001 | iid | 0.0% | 0.00% | 0 | 7.59% | True | 13 |
| reorder | 1 | adaptive_min50ms | 20261001 | iid | 0.0% | 0.00% | 0 | 1.45% | True | 3 |
| reorder | 1 | adaptive_min100ms | 20261001 | iid | 0.0% | 0.00% | 0 | 1.47% | True | 2 |
| reorder | 1 | adaptive_min150ms | 20261001 | iid | 0.0% | 0.00% | 0 | 1.45% | True | 3 |
| reorder | 1 | adaptive_min200ms | 20261001 | iid | 0.0% | 0.00% | 0 | 1.45% | True | 3 |
| reorder | 2 | adaptive_min50ms | 20261002 | iid | 0.0% | 0.00% | 0 | 14.12% | True | 19 |
| reorder | 2 | adaptive_min100ms | 20261002 | iid | 0.0% | 0.00% | 0 | 15.12% | True | 20 |
| reorder | 2 | adaptive_min150ms | 20261002 | iid | 0.0% | 0.00% | 0 | 14.12% | True | 19 |
| reorder | 2 | adaptive_min200ms | 20261002 | iid | 0.0% | 0.00% | 0 | 12.05% | True | 17 |
| reorder | 2 | fixed_500ms | 20261002 | iid | 0.0% | 0.00% | 0 | 7.79% | True | 11 |
| reorder | 3 | adaptive_min100ms | 20261003 | iid | 0.0% | 0.00% | 0 | 8.54% | True | 16 |
| reorder | 3 | adaptive_min150ms | 20261003 | iid | 0.0% | 0.00% | 0 | 10.84% | True | 17 |
| reorder | 3 | adaptive_min200ms | 20261003 | iid | 0.0% | 0.00% | 0 | 4.05% | True | 8 |
| reorder | 3 | fixed_500ms | 20261003 | iid | 0.0% | 0.00% | 0 | 6.67% | True | 9 |
| reorder | 3 | adaptive_min50ms | 20261003 | iid | 0.0% | 0.00% | 0 | 8.33% | True | 18 |
| combined | 1 | fixed_500ms | 20261001 | iid | 10.0% | 13.76% | 2 | 2.13% | True | 43 |
| combined | 1 | adaptive_min50ms | 20261001 | iid | 10.0% | 14.15% | 2 | 1.10% | True | 40 |
| combined | 1 | adaptive_min100ms | 20261001 | iid | 10.0% | 14.15% | 2 | 1.10% | True | 40 |
| combined | 1 | adaptive_min150ms | 20261001 | iid | 10.0% | 14.15% | 2 | 1.10% | True | 40 |
| combined | 1 | adaptive_min200ms | 20261001 | iid | 10.0% | 14.15% | 2 | 1.10% | True | 40 |
| combined | 2 | adaptive_min50ms | 20261002 | iid | 10.0% | 5.17% | 2 | 15.45% | True | 50 |
| combined | 2 | adaptive_min100ms | 20261002 | iid | 10.0% | 5.56% | 2 | 11.76% | True | 42 |
| combined | 2 | adaptive_min150ms | 20261002 | iid | 10.0% | 5.71% | 2 | 12.12% | True | 39 |
| combined | 2 | adaptive_min200ms | 20261002 | iid | 10.0% | 6.00% | 2 | 5.32% | True | 34 |
| combined | 2 | fixed_500ms | 20261002 | iid | 10.0% | 6.06% | 2 | 9.68% | True | 33 |
| combined | 3 | adaptive_min100ms | 20261003 | iid | 10.0% | 11.43% | 2 | 6.45% | True | 39 |
| combined | 3 | adaptive_min150ms | 20261003 | iid | 10.0% | 11.54% | 2 | 3.26% | True | 38 |
| combined | 3 | adaptive_min200ms | 20261003 | iid | 10.0% | 11.76% | 2 | 1.11% | True | 36 |
| combined | 3 | fixed_500ms | 20261003 | iid | 10.0% | 10.81% | 2 | 5.05% | True | 45 |
| combined | 3 | adaptive_min50ms | 20261003 | iid | 10.0% | 11.11% | 2 | 6.25% | True | 42 |

## 发送端迟到 ACK 与疑似早超时统计

| 条件 | 方案 | 迟到 ACK 均值 | 疑似早超时块数均值 |
|---|---|---:|---:|
| baseline | fixed_500ms | 0.00 | 0.00 |
| baseline | adaptive_min50ms | 0.00 | 0.00 |
| baseline | adaptive_min100ms | 0.00 | 0.00 |
| baseline | adaptive_min150ms | 0.00 | 0.00 |
| baseline | adaptive_min200ms | 0.00 | 0.00 |
| data_loss_10 | fixed_500ms | 0.00 | 0.00 |
| data_loss_10 | adaptive_min50ms | 0.00 | 0.00 |
| data_loss_10 | adaptive_min100ms | 0.00 | 0.00 |
| data_loss_10 | adaptive_min150ms | 0.00 | 0.00 |
| data_loss_10 | adaptive_min200ms | 0.00 | 0.00 |
| data_loss_30 | fixed_500ms | 0.00 | 0.00 |
| data_loss_30 | adaptive_min50ms | 0.00 | 0.00 |
| data_loss_30 | adaptive_min100ms | 0.00 | 0.00 |
| data_loss_30 | adaptive_min150ms | 0.00 | 0.00 |
| data_loss_30 | adaptive_min200ms | 0.00 | 0.00 |
| burst_loss_20 | fixed_500ms | 0.00 | 0.00 |
| burst_loss_20 | adaptive_min50ms | 0.00 | 0.00 |
| burst_loss_20 | adaptive_min100ms | 0.00 | 0.00 |
| burst_loss_20 | adaptive_min150ms | 0.00 | 0.00 |
| burst_loss_20 | adaptive_min200ms | 0.00 | 0.00 |
| delay_50ms | fixed_500ms | 0.00 | 0.00 |
| delay_50ms | adaptive_min50ms | 0.00 | 0.00 |
| delay_50ms | adaptive_min100ms | 0.00 | 0.00 |
| delay_50ms | adaptive_min150ms | 0.00 | 0.00 |
| delay_50ms | adaptive_min200ms | 0.00 | 0.00 |
| reorder | fixed_500ms | 10.67 | 10.67 |
| reorder | adaptive_min50ms | 12.67 | 10.67 |
| reorder | adaptive_min100ms | 11.33 | 10.00 |
| reorder | adaptive_min150ms | 11.67 | 10.67 |
| reorder | adaptive_min200ms | 8.67 | 8.33 |
| combined | fixed_500ms | 6.00 | 6.00 |
| combined | adaptive_min50ms | 8.67 | 7.67 |
| combined | adaptive_min100ms | 5.67 | 5.67 |
| combined | adaptive_min150ms | 5.00 | 5.00 |
| combined | adaptive_min200ms | 3.33 | 3.33 |

## 口径

- 文件完整与流程成功分别统计：最终 ACK 全丢时，文件可能完整但发送流程失败。
- 本汇总仅面向本机模拟代理实验；双机真实 Wi-Fi 结果由 `lan.py` 在独立目录单独汇总，二者不混算。
- 历史旧日志缺失的新增指标统一标为 `未采集`；新日志中分母为零或无无歧义 RTT 样本时记为 `—`。
- `success_seconds_mean/min/max` 只含流程成功轮次；没有成功轮次时留空。
- `failure_seconds_mean/min/max` 单独统计失败停止时间；逐轮耗时与原因见 [failures.csv](failures.csv)。
- 重传次数、重传字节和 ACK 等待时间均保存均值、最小值与最大值。
- 观测时长包括失败轮次，不能把失败的裸 UDP 耗时当作完整传输性能。
- 总应用层字节包括首包/重传的 24 字节应用层头、负载以及接收端返回的 ACK 报文，不含 UDP/IP 头；额外流量开销比 = (总应用层字节 - 文件字节) / 文件字节，仅统计文件完整交付的轮次（未完成轮次留空，整组无完整交付时记为 `—`）。
- 相同种子固定代理的随机决策流，但协议发送次数不同，逐包故障不必相同；操作系统调度也会影响时延。
- raw.csv 是逐轮原始指标；每轮目录的 JSONL 保存实际收发、注入故障、超时与写入事件。

## 图表

![文件完整率](completeness.svg)

![观测时长](duration.svg)

![有效吞吐](goodput.svg)

![重传](retries.svg)

![等待](ack-wait.svg)

![RTT 与 RTO 变化曲线](rtt-rto.svg)