# Does your adapter change what the next decision can fix?

`handoff-audit` compares **available actions**, not model scores. Use it for a fixed skill with two continuations and two disturbance levels. Neither images nor simulator access are required to **score** the ledger. Real runs or an existing archive are required to **fill** it. Do not send this ledger to the policy.

### 1. Freeze the comparison before recording outcomes

Predeclare one independent task judge, the native and alternative adapters, the two interruptions, the identical continuation commands, and the requests. Include the environment, initial condition, controller, interface, budget and seed in the request registration. Use one ID per request and one file per grade. Save the following structure as `plan.json`, replacing the placeholder by the SHA-256 of your frozen judge specification (including the grade). Use IDs of at most 96 ASCII letters, digits, dots, hyphens or underscores, starting with a letter or digit.

```json
{"schema":"handoff-opportunities-v1","judge":"<64 lowercase hex>","requests":["start1-taskA"],"doses":["light","heavy"],"candidate":"adapter-b"}
```

Record the SHA-256 of the **file bytes** outside the submission. Do not change line endings after hashing. The two levels stay ordered as given, even if the ledger is shuffled.

### 2. Record all four cells per request and disturbance

`ledger.json` is an array of rows like the following. Each request needs eight rows: two doses × `native` or your `candidate` × `continue` or `patch`. A failure is `false`; a missing, timed-out, unverified or unexecuted alternative must not be filled with `false`. If you lack a cell, do not use this complete-pair analysis.

```json
{"request":"start1-taskA","dose":"light","mode":"native","choice":"continue","judge":"<as above>","pre":"<digest>","handoff":"<digest>","suffix":"<digest>","execution":"<digest>","passed":true}
```

Have the evaluator record lowercase SHA-256 commitments to:

- `pre`: the physical start and trajectory up to the intervention. All four cells must agree.
- `handoff`: the state history immediately before the decision. It must match within an adapter, **not necessarily across adapters**. Do not use the native supervisor reply for the changed scene.
- `suffix`: the delivered commands from the end of the interface intervention. The two choices must differ. The same choice must have the same suffix in both modes. If you keep replanning or use two different skills, this design is not applicable.
- `execution`: the physical execution identity, bound to the start and complete command bytes. Do not issue multiple receipts for the same rollout. This complete design requires distinct identities; identical deliveries need a separate equivalence control, not a rerun.

The tool verifies pairing, unique receipts, a fixed judge, complete roster and digest consistency. It cannot prove that an external host told the truth. The [physical example](roundtrip494.py) uses separately checked original and replay receipts. It takes the common suffix from the admission-time byte comparison to the reference, not from reconstructed commands.

### 3. Compare and interpret

Independently seal `ledger.json`. Replace `PIN` and `SEAL` with the two exact file digests. Do not use the canonical hashes of the public result cards here.

```sh
python -B -I -S scripts/vla_diag_rua.py handoff-audit --plan plan.json --pin PIN --ledger ledger.json --seal SEAL --text --out decision.json
```

Read `result.matrix` with **native rows** and **candidate columns**: `neither`, `continue_only`, `patch_only`, `both`. Changes can cancel in overall success. `original_best_fixed` uses the successful native option (continue on ties); `achievable` lets each site use either actually measured branch. `lost_but_recoverable` counts losses fixed by switching the choice, `became_impossible` counts losses where neither of these two branches could work. `newly_possible` is separate. `passed_both_doses` counts requests, not sites. These are hindsight comparisons, not instructions to the policy and not estimates for untested actions.

To try an invented example, run this from the repository root. It creates a new directory, prints both digests, and refuses to overwrite. The fixtures are not physical evidence. Use the new paths in the command above.

```sh
python -B -I -S experiments/shared/codex-494-rua-delegation-headroom/test_portable494.py --example new-demo
```
