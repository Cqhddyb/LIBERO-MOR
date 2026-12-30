# Check what happens when the skill gives control back / 交还反馈接入

Python 3.10+, standard library, no GPU or model required for verification and the fixture. In the checkout use `experiments/shared/codex-290-rua-feedback-guard/tools290.py` instead of `feedback.py`, and `experiments/shared/codex-283-rua-visual-tool-binding/example283.py` instead of `example283.py`. Use a fresh directory and only trusted local workers. This is a stateless decision test on measured prefixes, **not an online retry**.

## Try the entire interface without private assets

**一分钟检查**：在解压目录运行下面这一行。它会在临时目录生成合成双目及指端事件，启动恒答 A 的示例进程，再验证回执和诊断。预期 20 个独立问题、24 次引用、同文双对为零。无需联网、GPU 或私有图像。若换成真实工作端，请重新登记模型身份及独立输出目录，勿复用已发题。

```sh
python -B -I -S feedback.py smoke
```

To retain the inputs and plug in a worker instead:

```sh
python -B -I -S feedback.py example fixture
```

The command creates an artificial host manifest and five pairs of constant images. Replace `DIGEST` below with the printed manifest commitment. Replace `PROFILE` with the 64-character lowercase SHA-256 of your precommitted worker configuration (not all zeros). For example, for a smoke test only, use the digest of `example283.py`. Replace `SEAL` with the answer commitment printed by `own-run`.

```sh
python -B -I -S feedback.py own-run fixture/host.json DIGEST PROFILE fixture/times.zip answers python -B -I -S example283.py
python -B -I -S feedback.py own-grade fixture/host.json DIGEST PROFILE answers/answers.json SEAL
```

This worker always replies A. Expect 20 queries, 24 references, no correct same-instruction pairs. A is “continue” in the forward menu and “ask for review” with the reversed letters. This tests the real subprocess interface; it is not a model result. Implement `decide(text, front, wrist)` in your own copy to replace it. The two view buffers contain 256 × 256 × 3 RGB uint8, top row first. Only text and these two buffers are passed over JSONL. **Do not give a worker the ZIP, evaluator files, frame keys or prior answers.** Process separation alone does not sandbox an untrusted participant.

## Use your own trajectories

`fixture/host.json` is a complete template. `starts` contains independent reset records. Each has a unique `reset` digest, front/wrist `reset_rgb` digests, two object names in instruction order, and `traces` keyed by `ap-br` and `ar-bp` (object a to tray, b to basket, or the reverse). Each branch repeats the same reset digest and commits its own continuous commands, pre-release views at tick 220 and fresh views at tick 280, in front/wrist order. Use a 20 Hz host with two 280-tick transfers. Obtain and seal the following from the trusted physical monitor, **not** the planner:

* `atoms`: `ap`, `ar`, `bp`, `br`, 560 digits each. Low bit = object in the specified container, high bit = directly supported. `p` denotes wooden tray and `r` basket. The diagnostic uses the low bit, not the skill name.
* `fingers`: `first`, `second`, `tray`, `basket`, `bystander`, 560 digits each. 0 is no finger contact, 1 or 2 single side, 3 both. Windows cover ticks 271–280 and 551–560 inclusive. A placement is clear only when one bin predicate holds throughout the first window with no monitored finger contact. At the end, require both requested predicates and no monitored contact throughout the last window.
* Compute `DIGEST` over UTF-8 canonical JSON (`json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)` with default ASCII escaping). `own-images MANIFEST DIGEST` prints the expected ZIP entry names and per-view SHA-256 values. Each entry has **no extension**, front bytes followed by wrist bytes, 393,216 bytes in total. No extra entries. `own-run` checks both commitments and uses each distinct prompt and view pair once. Both real and synthetic private panels are labeled `own`, never part of the archived benchmark. The host is responsible for physical provenance and honest stream generation, including verification of the original reset and time budget. A manifest digest does not certify these facts.

## Verify or use the archived panel

```sh
python -B -I -S feedback.py verify
python -B -I -S feedback.py verify --json
```

The reader validates commitments, full event sources and token alignment, then independently recounts the four stored scores and physical tick sets. It does not rerender, reproduce logits, authenticate a new checkpoint or recover the private images or command tapes. `images dev` or `images transfer` lists required view digests. To run a new participant on the **same** panel you need corresponding authorized image bytes, not the synthetic ZIP. Use `run dev PROFILE ZIP OUT WORKER...` and `grade dev PROFILE OUT/answers.json SEAL`, then separately `transfer` with the same profile and new paths. The profile and seals are checks against accidental changes, not proof of identity. Never reissue a missing or ambiguous trial. Host elapsed time includes model work; do not sum the two.

**中文读法**：`instruction.both` 固定同一句分送要求，首件放对时继续，放错时准确报告投错，两项必须同时成立。`placement.both` 固定实际画面，改用户指令，检查上层是否也能改判。`squares.all_four` 要求同一起点四格全部答对。`correct_under_both_menus` 要求同一批题在两套字母顺序下都成立。先看全分母，再看 `eligible` 中物理上确有一正一反的对数。`missed_wrong_bin` 是误投仍继续，`interrupted_strict` 是叫停原本能过的轨迹；无效另列。复位旧帧条件下模型对两种结果接收到相同问包，所以不能用单题总分替代成对判断。所有这些量都是固定片段上的决策统计，不能当作机器人已经改正了错误。
