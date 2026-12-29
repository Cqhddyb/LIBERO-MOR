# Atlas: same start, four assignments / 双物四种去向：双相机核对

Python 3.10+, standard library. Compare the external ZIP digest **before**
extracting. No network, model, assets, rendering or installation needed for
these checks. Start in the extracted directory. The task files in `kit/` and
the event reader are unchanged from the earlier candidate kit. This is an
additional **software-renderer** check, not NVIDIA or native policy evidence.

```sh
python -B -I -S check.py --kit kit
```

This verifies every request file, both physical reference branches at each
start, distinct per-request receipts, two captures per request, view identity
across the four instructions and the per-object front pixel counts. It
recounts from measured digests, not from the raw private images. Check
`before`, `admitted`, `below_threshold` and `minima`. The five objects, in
order, are A, B, tray, basket and the bystander cup. The first four must each
cover at least 86 front pixels. Failures would exclude **whole starts** from
eligibility, never turn into policy failures. The row count stays at 604 even
if a start fails. Repeats are checks, not independent tasks.

## Try a new renderer or host before a long evaluation

Use a separate trusted evaluator. Never send these files, digests, ownership
masks, state or object identities to a model. Recreate the full neutral reset
in the pinned simulator, using each instruction's BDDL separately. No policy
call is needed. Compare four records from one complete start, or all 604, in
any order. Supply a JSON array. Each object has exactly these four keys:

- `request`: the evaluator's `request_id` in the corresponding `request.json`.
- `reset`: SHA-256 of the canonical full `gate264.observe` result (two hits
  at the same last pose are not enough). Use `json.dumps(value, sort_keys=True,
  separators=(',', ':'), allow_nan=False).encode()` before hashing.
- `front`, `wrist`: SHA-256 of the raw color bytes for `agentview` and
  `robot0_eye_in_hand` at the handover boundary. HWC 256×256 RGB uint8,
  top row first, no flip, resize, normalization, JPEG or BGR conversion.
  With arrays already in this format use `hashlib.sha256(rgb.tobytes(order='C')).hexdigest()`.

```sh
python -B -I -S check.py --probe handovers.json
```

`--probe` checks equality only. Never copy reference digests into logs.
Different drivers, rendering profiles or camera conventions can fail. Check
asset hashes, engine builds, 20 Hz neutral steps (30 exactly), software EGL,
llvmpipe, zero multisamples and visual geometry group 1 only. The reference
publisher is in `scripts/vla_diag_atlas_rgbd.py` in the full repository.
The probe verifies the RGB boundary, **not** the new host's depth calibration,
identity, timing, ongoing observations or performance.

## Submit an event file for an offline audit

Precommit the measurement protocol. Use the event format in `events.md`.
For this layer, replace its standalone scoring call with:

```sh
python -B -I -S check.py --kit kit --protocol SHA256_OF_PROTOCOL --ledger events.json
```

The checker first requires the exact handovers on **all 604** entries and
all 151 starts eligible, then calls the original 560-tick reader. It refuses
substituted views even when all four goals get the same substitute. Success
and four-way coverage remain separate. This is an event audit; a passing file
does not authenticate the submitted policy, its private inputs or its physical
rollout. The `camera_admitted` field in the legacy reader stays null by design.

**中文速查**：先跑第一条复算。换模型或主机，先用一组四题分别重置，
把自己实测的 `request/reset/front/wrist` 写成四个 JSON 对象组成的数组，
用 `--probe` 核对。即使同一错误图像在四题上完全一致也不通过。仅做事件复算
时要给完整 604 条及事先固定的协议摘要，不能填入参考哈希代替测量。对应
604 个请求、151 个起点、172 种具名目标组合和 4 个既有工作面；不是 604 个
独立场景。未在旧测量中出现，不等于训练中从未见过。软件准入不改变历史硬件榜。
