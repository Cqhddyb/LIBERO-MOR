# RUA visual tool binding / 双物视觉路由接入

**Python 3.10+, standard library.** Check the archive SHA-256 supplied outside
this package before extraction. From a new extraction directory:

```sh
python -B -I -S router.py verify
```

This recomputes the archived development and transfer cards from physical
references, measured image digests and four next-token scores, not the model.
It does not reconstruct or distribute camera frames. Timing values are from
the original worker and host. They overlap; never add them together.

**中文速查**：`verify` 不需要显卡、模型或图像文件。先看
`transfer.card.menus.forward.real.by_goal.split.both`，即同一句分送指令的
两种真实布局是否都选对，再看 `layout.split` 的原位和换位差异。`shared`
表示两件物品同箱，不需要辨别左右。`gray` 是恒灰对照，`reversed` 反转的是
字母与工具的对应关系，不是翻转图片。数据只表示工具选择，不能当抓放成功率。

## Connect another trusted, stateless worker

The caller owns the evaluator. Its manifests, archive filenames, task files,
position keys and receipts must never enter the model context. Use a separate
trusted process. The JSONL interface is not an operating-system sandbox.

1. Obtain verified private handover frames or reproduce them with the pinned
   software camera and exchanged scene definitions in the full repository.
   Do **not** reissue an existing experiment. To list the expected raw image
   digests and ZIP entry names for your own observations:

   ```sh
   python -B -I -S router.py images dev
   python -B -I -S router.py images transfer
   ```

   Build one ZIP per split. For each output entry, its key names one file with
   no suffix, containing front then wrist, each raw 256×256×3 RGB uint8 HWC,
   row zero at the top. Each file is 393,216 bytes. The two corresponding
   values are SHA-256 of the respective frames. The name is SHA-256 of the
   *binary* concatenation of those two digests. No other ZIP members. There
   are 8 files for development and 292 for transfer. Gray inputs are generated
   by the host. The kit intentionally contains no private image archive.

2. Freeze a SHA-256 profile covering your source, checkpoint, processor,
   choice rule and runtime. Adapt `decide` in a copy of `example283.py`.
   It currently always returns A, not a learned decision. Each input line
   contains `text` and `rgb` (base64 of the frame pair). Return one JSON line
   with `question` and `answer` as in the example. `question` is SHA-256 of
   the raw 32-byte digests of UTF-8 text, front and wrist in that order. Only
   A, B, C and D are legal; a different short answer becomes INVALID. Missing,
   malformed or misbound replies interrupt the run instead. For a matching
   decision rule use the largest of the four next-token logits, marking exact
   ties INVALID. A different rule requires a separate named profile.

3. Use new result directories. Replace `PROFILE` and `SEAL` with your profile
   digest and the independently saved digest printed after the run. Do not
   repeat a missing or uncertain call. A failed process leaves its issued
   and returned records for inspection. Complete and freeze development
   before transfer; use exactly the same worker. Run one command per split.

   ```sh
   python -B -I -S router.py run dev PROFILE my-dev-frames.zip new-dev python -B example283.py
   python -B -I -S router.py grade dev PROFILE new-dev/answers.json SEAL
   ```

   Replace `dev` with `transfer` and choose a distinct ZIP, result path and
   answer seal for the second split. This local runner does not launch a
   remote job or manage GPUs. It cannot certify participant identity or
   enforce that an external model did not inspect evaluator files.

## Counts and denominators

Each start has four instructions and two physical placements. The two aliases
and the real/gray inputs describe the same routing opportunities. Deduplicate
identical text and views only for a stateless worker. `references` includes
all reuses; `distinct` is the number of unique prompt/image inputs. The
`letters_by_reference` distribution includes reuses. `both` requires the
correct tool in both layouts, not merely a changed prediction. Invalid calls
stay in the denominator. The 146 transfer starts are distributed over four
existing surfaces, with object combinations disjoint from development.

A tool places the left and right targets as viewed in the front camera. T is
the wooden tray, B the basket. Forward A/B/C/D correspond to TT/TB/BT/BB;
reversed A/B/C/D to BB/BT/TB/TT. A model can exploit position or lexical
regularities. Neither an alias effect nor a changed prediction by itself
proves understanding. No skill executes in this panel.
