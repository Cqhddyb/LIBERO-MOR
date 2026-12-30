# How long was the robot waiting? Three wall clocks for the same 144 positions

[Registration](../2026-12-31-codex-335-rua-clock-accounting.md) · [Timing card](card.json) · [Accounting reader](account335.py) · [Bounded index](index.json) · [Original transfer panel](../codex-332-rua-tabletop-transfer/README.md)

**墙钟比模拟钟短，机器人仍会停下来等上层回答。** 同一批 144 个位置，控制墙钟比模拟钟短 3,023.836 秒，但记录到的等待仍有 611.382 秒，平均每个位置 4.246 秒，占控制时间 20.22%。因此评测至少要分别报告模拟时长、服务实际阻塞和带范围的墙钟。把独立物理回放也计入分母，模拟秒 / 墙钟秒会从约 2 降到 0.842；变的是计时范围，不是模型、机器人或任务成功率。

This is a retrospective **accounting check**, not a performance comparison. It fixes the first nine verified 8B blocks at `1ecf666`, not the whole evaluation. It does not select a subset by outcome. The reader opens only the declared `report.json` files, never the worker, ledger or answers. It returns no score, even on a full panel.

## Denominators

- 9/40 blocks, 144/640 registered positions, three physical grants per position here. All 432 issued grants returned on tick, none were withheld after invalid decisions. Each issued grant lasted 280 ticks at 20 Hz. The numerator in every row is the same 120,960 online ticks or 6,048 simulated seconds. Do **not** count replay ticks a second time.
- The supervisor received two questions per position. The first uses two service calls, the second one. The 432 service calls and 432 physical grants happen to agree here. If the first answer is invalid, the host has already made two calls but issued only one grant. A missing due return is not an abstention. The 72 repeat calls are counted within blocks, not across the whole experiment.

| Wall-clock scope | Seconds | Wall minus simulation (s) | Simulated seconds per wall second |
|---|---:|---:|---:|
| Control only, including response waits | 3,024.164 | −3,023.836 | 1.999891 |
| Online deliveries including setup | 3,309.727 | −2,738.273 | 1.827341 |
| Manager including qualification, prefixes, independent replay and closure | 7,184.921 | +1,136.921 | 0.841763 |

The rows are **nested**, not additive. Each ratio divides the sum of simulated durations by the sum of the selected wall durations. Management time is the sum of seven [adjacent intervals](../codex-329-rua-tabletop-small-peer/audit329.py) inside each run, not calendar time between commits. It includes 2,926.380 s of independent replay and excludes time between blocks, queueing for a machine and subsequent publication. The extra 285.563 s in online delivery relative to control is not a camera measurement.

**Do not add the service timer to waiting.** Service (603.326 s) is part of exchange (608.082 s), which is part of waiting (611.382 s), which is part of control. The differences, computed in integer nanoseconds before rounding, are 4.755 s for exchange outside service and 3.301 s for waiting outside exchange. The remaining 2,412.782 s of control was not blocked on replies. The data do not partition that remainder into camera and physics costs or isolate pure model computation. These lockstep records do not estimate per-call tails, real-time deadline misses or Pace success.

## Recompute from a checkout

Use Python 3.10+ with the standard library. The [synthetic checks](test_account335.py) need no data. The second command reads just the nine reports. The final two require the original Git history and separately reconstruct the commitments and the arithmetic from the original additions, respectively.

```sh
D=experiments/shared/codex-335-rua-clock-accounting
R=experiments/shared/codex-332-rua-tabletop-transfer/receipts
python -B -I -S -m unittest discover -s "$D"
python -B -I -S "$D/account335.py" "$R" --index "$D/index.json" --seal 2974ecb7cc4ecd57053cab61329c5f293e0b19f345af7863aff5fac82894e8da --verify "$D/card.json"
python -B -I -S "$D/history335.py"
python -B -I -S "$D/audit335.py"
```

**For a new registered transfer participant**, use the same command without `--verify`, supplying the root containing the participant directories and a trusted accounting index. Each item commits to `block`, `plan`, `receipt` and `report` in order starting at zero. Obtain these from the organizer's independently retained commitments when each block is verified. The report digest and external seal use SHA-256 of canonical JSON (sorted keys, ASCII escapes, no whitespace or trailing newline). Do not derive the trust anchor from an untrusted submission. The reader checks exactly that prefix, not the absence of later reports or the origin of the physical evidence. The index is deliberately incompatible with the scoring index. Use [the full reader](../codex-332-rua-tabletop-transfer/score332.py) only after all 40 receipts are independently verified.

## Tiny standalone kit

[Instructions in Chinese and English](RUN.md) · [Deterministic builder](kit335.py). From this directory run `python -B -I -S kit335.py clock.zip`; use `python -B -I -S kit335.py --verify clock.zip` to byte-check a copy without extracting it. The 13-file archive contains only the reader, instructions, index, card and nine report files (28,295 bytes; SHA-256 `3757c3ae8e87e19fe113d7d74e5c143779b781f8929410ff82c42f362bb798fa`). Obtain the digest independently before opening a supplied file. The Git-history checks are checkout-only.
