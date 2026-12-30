# RUA 交还与时钟复核 / Report-only audit

Python 3.10+，仅标准库。先向发布者独立核对 ZIP 的 SHA-256，再解压至新目录，在本目录执行：

```sh
python -B -I -S account335.py receipts --index index.json --seal 2974ecb7cc4ecd57053cab61329c5f293e0b19f345af7863aff5fac82894e8da --verify card.json
```

程序只读九份报告，输出应与 `card.json` 一致。只覆盖已核的 8B 00–08（144/640 个位置），不能给出任务成绩。`grants` 区分实际委托、交还与拒答后未发；`wait_ns` 为控制中阻塞时间。`wall` 里的三个对象是同一批物理拍的不同计时范围，不能相加。`disjoint_ns` 的七项**可以**相加，恰为九块管理器区间总时长。回放不计在线等待，工作端服务不是纯 GPU 用时。未测到的速度或成功率不要补零。

Verify the ZIP digest independently before extraction. Run the command above from the extracted directory. No checkpoint, simulator, network or extra libraries are needed. `score: null` is intentional. These are elapsed times from recorded lockstep runs, not a fresh speed measurement on your computer. The same 6,048 simulated seconds divided by control time, online delivery time and manager time yield 1.999891, 1.827341 and 0.841763 respectively. All 432 issued grants returned on tick. Response blocking occupied 611.382 seconds, including exchange and service, or 20.22% of control. No per-call percentile, camera cost or deployment deadline outcome can be recovered from these block totals.

To audit another independently verified 332 prefix, supply its own receipt directory, accounting index and independently retained seal and omit `--verify card.json`. An accounting index cannot authorize scoring. This tool checks the consistency and integrity of published summaries, not the underlying physical evidence or the authenticity of an untrusted submission.
