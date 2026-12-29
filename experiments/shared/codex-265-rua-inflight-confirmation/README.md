# Did an unconfirmed action actually move the robot?

[Protocol](../2026-12-29-codex-265-rua-inflight-confirmation.md) · [Host test](../../../scripts/vla_diag_rua_inflight.py) · [Offline adapter guide / 中文接入](portable.md) · [Physical evidence](complete.json) · [Card](card.json)

**A missing acknowledgement is not a measurement of movement.** At the sixth command of a delegated block, the host confirmed five actions. In one run the simulator stopped before the next step; in its matched control the simulator executed that step but the callback never returned an observation. The host reported the same unknown status and withheld control in both cases. Independent state and joint traces distinguished them. Reissuing the sixth action would risk applying it twice.

## Controlled MuJoCo evidence

Four [reset-qualified table starts](../codex-264-atlas-tabletop-sorting/README.md), one fixed continuous seven-channel command tape. Use 4 direct ticks, then 12 ticks by the selected writer, then 4 direct ticks **only when confirmed**. Inject an exception at position 1, 6 or 12 of the middle block, immediately before or after the underlying step. Separately discard only the outer response to a completed block. Both conditions use the same one-shot [host](../codex-125-rua-deadline-receipts/README.md). The host has no access to the evaluator's motion trace. This is not a test of wall deadlines, policy success, real-network fault rates or physical hardware.

| Middle writer | Paired faults: identical host records but one different step | Entries / confirmed / applied in faulted middle blocks | Lost outer responses resolved via ticket lookup |
|---|---:|---:|---:|
| Direct | 12/12 | 152 / 128 / 140 | 4/4 |
| Delegated skill | 12/12 | 152 / 128 / 140 | 4/4 |

Each writer has 24 faulted trials and four outer controls. The table excludes the common prefix, any tail and the outer controls from the three middle-block counts. Every ambiguous pair differed in the seven arm joint positions, not just the simulation clock (maximum absolute single-joint difference per pair 0.000664–0.001730 radians). No unknown grant permitted further motion. The eight outer controls completed new direct tails without resending the original request. Do not infer an average missing-action correction of one half: **the two injection positions were deliberately balanced**.

Across 56 branches, all 632 applied commands and corresponding state and joint sequences matched the appropriate prefixes of four independent 20-tick native references. The 28 matched Direct and delegated paths agreed at fixed injection and surface. References are shared within each surface, and the first 14 controls are included once. Only taps at a serial one-step boundary are probed. For queued backends instrument actual execution and possible outstanding commands explicitly. Report an uncertain physical outcome as unknown, not model failure or a successful hand-back.

## Verify or test your adapter

From the repository root, Python 3.10+. The first command uses only the standard library. The host and ZIP checks require NumPy. Full experiment tests also use Pillow.

```sh
D=experiments/shared/codex-265-rua-inflight-confirmation
python -B -I -S "$D/card265.py"
python -B scripts/vla_diag_rua_inflight.py
python -B -I "$D/bundle265.py" RUA-Confirmation-265.zip
python -B -I -m unittest discover -s "$D"
```

The portable ZIP has 15 files, 114,310 bytes, SHA-256 `6825673f6a8339e66997a34cbbcaa40ee33494c233524757899b5a891d58309e`. In a fresh extraction run `python -B -I verify.py --synthetic` and see [the adapter contract](portable.md) to replace the trusted host factory. The 50 synthetic cases include every middle-block position and are **not** the 56 physical controls. Do not use the fault injector with a real robot.

To independently reproduce under a new registration, use the [264 reset stack](../codex-264-atlas-tabletop-sorting/README.md), CUDA visibility empty, no renderer, and an unused working directory. Run `run265.py pilot NEW`, check `pilot.json`, then `run265.py remaining NEW --pilot-pin DIGEST` where the digest covers canonical pilot JSON without newline. Keep all attempted assignments, including failed ones. The public card recomputes summary evidence, not private simulator states. It does not certify a future policy or an external host.
