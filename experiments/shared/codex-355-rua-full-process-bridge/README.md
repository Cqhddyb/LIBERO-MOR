# Codex 355 · RUA → canonical full-process Diagnostic Card bridge

This experiment closes a missing benchmark plumbing step: a RUA host receipt can
now be converted into the same backend-neutral episode row used by native VLA
and RoboTwin/WAM, **but only when an independent VLA-Diag checker supplies the
physical outcomes**.

## Contract v2 (Codex 362)

`to_episode_row(receipt, checker)` accepts a **044 Exam receipt**, not an
ASPIRE `report.json`, a Playground session or the [359 wire projection](../codex-359-rua-aspire-wire/README.md).
Use the [044 host](../codex-044-rua-roborsibench-live-host/roborsi_live_host.py)
canonical encoding (including ASCII escapes), and supply a separate checker
object like the one in the [integration tests](test_rua_full_process_bridge.py).

- The checker must record `host_receipt_sha256` from the exact observed host
  receipt. Never append a digest to unpaired historic data to make it fit.
  A hash checks the join, **not** the trustworthiness of the judge or replay.
- Check request order, frames, references, exact step charges and final status.
  An unresolved status query terminates execution: NC, no outcomes, no event
  labels or replay credit. Another dispatch is invalid. A partial/zero action
  cannot produce a scored row here. Preserve such attempts in the schedule;
  do not silently drop or retry them.
- Worker `done`, `give_up`, or an official score never fill physical outcomes.
  A scored checker must supply trajectory, checker and independent replay
  digests and strict, relaxed and weak outcomes. `strict20` may be null when
  not followed. Do not manufacture these fields from a transport log.
- Available timings use the same episode boundary: match 044 wall and
  inference-wait milliseconds after conversion to seconds. RTF is sim/wall;
  do not infer simulation seconds from the host step count alone.
- The host remains score-free (`physical_trials = model_scores = 0`, no
  official ASPIRE or native leaderboard claim). 044 rejects the sealed tasks.
  [041](../codex-041-full-process-diagnostic-card/full_process_card.py) validates
  the result and forms `suite::task_id` once; e.g. `task_id` is `"2"`, not
  `"libero_goal::2"`. No new denominator is introduced.

## Scope

Pure Python conversion and tests only. No model, simulator, GPU, external
service, policy checkpoint or physical trial is started.

## Verification

```powershell
python -m unittest discover -s experiments/shared/codex-355-rua-full-process-bridge -p "test_*.py" -v
```

The physical RUA execution remains a separate experiment. It must first pass
Codex 354 manifest preflight, Codex 351 subprocess IPC, service-health receipts,
independent physical check and CPU/no-render replay.
