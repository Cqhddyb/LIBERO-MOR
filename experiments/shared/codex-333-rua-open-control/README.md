# Which commands change when a supervisor can take control back?

[Registration](../2026-12-31-codex-333-rua-open-control.md) · [Run the example / 中文接入](portable.md) · [Host and receipt reader](../../../scripts/vla_diag_rua_open_control.py) · [Adapter example](example333.py) · [Tests](test_open333.py) · [Release digest](archive.json)

A change of writer is not necessarily a change of action, and a different action is not evidence of recovery. This track gives the upper controller a real continuous command channel **as well as** a delegation decision. The lower controller proposes a separate block from the same observation. It is different from [changing the authorized writer for a single learned policy](../codex-188-rua-live-learned-handoff/README.md) or [choosing between fixed tools](../codex-322-rua-tabletop-participant/README.md).

## What stays fixed?

One new front/wrist RGB pair, the measured pose and gripper state, the user instruction, both actor calls and a single issued 10-tick command block per decision. Every block is re-planned, including one where a writer is required to continue. No arm gets a second attempt or a reset at hand-back. The four policies below are **permissions applied to the same pair of actors**, not four different models.

| Arm | Permission | Synthetic fixture: delegated blocks returned | With ticks left |
|---|---|---:|---:|
| Direct | Always apply the upper controller's 7D float32 commands | 0 | 0 |
| Fixed | Always apply the other controller's commands | 28 | 27 |
| Hybrid | Choose either writer at each 20-tick opening | 14 | 14 |
| Takeover | Also let the upper controller reclaim the next half of a delegated window | 7 | 7 |

The example uses a fake display, two deterministic callbacks and a logical clock. Each arm has 28 paired queries. In the last two arms the writer first differs at tick **10**, but the first three commands from the two writers match. The first differing command is at tick **13**. After the histories split, even the same controller can issue different commands from the two different wrist observations. Thus 70 ticks have different writers and 98 have different commands in this fixture. Another test uses equal proposals: seven takeovers then change **zero** commands. Neither case measures task success or model quality.

## Reproduce without a model or simulator

From a source checkout, Python 3.10+ and NumPy:

```sh
python -B -I experiments/shared/codex-333-rua-open-control/example333.py
python -B -I -m unittest discover -s experiments/shared/codex-333-rua-open-control
python -B -I experiments/shared/codex-333-rua-open-control/bundle333.py open-control.zip
python -B -I experiments/shared/codex-333-rua-open-control/bundle333.py --verify open-control.zip
```

The builder replays the self-test and independently invokes the receipt reader in a temporary directory from its own allowlisted bytes. It does not extract supplied archives. The 9-file ZIP has 77,156 bytes; SHA-256 `e6fdb0730bf90354f5c1666999ae72e95846e9cd69406a4473c603d171e75ef4`. Check that value independently before extraction. No assets, model weights, command tapes or private observations are included.

**Scope.** This is a matched-call lockstep control, not on-demand serving or real-time Pace. Call costs need not match. The transport card has no task score. Verifying recorded packet, action, timing and grant commitments does not establish their origin, physical replay or the success of a manipulation. Keep incomplete and ambiguous sessions in the experiment log, never resubmit their keys and never silently drop them from a comparison.

## Real reset qualification (source checkout only)

[Two independent process records](reset.json) · [Reader / acquisition](reset333.py) · [Negative tests](test_reset333.py). The check is offline and standard-library only:

```sh
python -B -I -S experiments/shared/codex-333-rua-open-control/reset333.py --verify experiments/shared/codex-333-rua-open-control/reset.json --pin 87d304f35640f5ab19a30a77f00805a3b617be1c672f8173a06a480fb0402d25
```

On one **generated** kitchen start, each process ran 30 neutral preparation ticks. Both sessions yielded the same state trace and handover packet. Two front/wrist pairs per process agreed within and across processes; reading the cameras did not change the measured state. CUDA was hidden; physics ran on CPU with native GLFW offscreen rendering on Windows. This does **not** establish cross-platform pixel identity or imply CPU-only rendering. The reader validates the paired records against a separately retained commitment, not the origin of the pixels. No participant was called and no task was scored. Do not run acquisition to verify the records. The synthetic ZIP stays unchanged.

## Two separate controller processes

[Implement one of the two workers](../../../docs/vla_diag_rua_open_control.md) · [Data-only worker module](open_worker333.py) · [Host adapter](open_pipes333.py) · [Reproducible kit](bundle_pipes333.py) · [Release digest](pipes_archive.json)

From the checkout, use `python -B -I experiments/shared/codex-333-rua-open-control/exercise333.py exercise`. No model, GPU or simulator is needed. This launches new processes for both roles in each arm. The 224 synthetic proposals, 1,120 issued commands, input commitments, selections and returns match the in-process example, ignoring only time and the distinct enrollment. The output commitment is `71985d36114d36a894af996cb08873112ebbb990731c9f14e67f9f0a1eef12a2`.

To build the separate 15-file kit run `python -B -I experiments/shared/codex-333-rua-open-control/bundle_pipes333.py two-workers.zip`; add `--verify` to compare an existing file with an allowlisted build without extracting the external file. Check SHA-256 `66f6f6ea34c3bca81c699f8e7057bf7446625c14137c0af8cc2614029aac9efe` independently. This is not the nine-file in-memory exercise above. Passing either self-test is not a physical outcome. The lightweight worker omits the evaluator; local process separation alone is not a sandbox.

## Paired physical check: commands, actuator and outcome are different measurements

[Full diagnostic card and offline commands](j2.md) · [Eight-trial receipt](j2.json.gz) · [Independent reader](pair_j2_333.py) · [Regression checks](test_measured333.py)

In a single generated **living-room** start, a six-tick shoulder torque change moved the end effector by up to **6.04–6.38 mm before the two command streams diverged**. All four same-permission comparisons had identical first 20 commands. At a later midpoint a different delegation proposal did not change the writer. Across permissions, allowing takeover changed both the executed actions and motion, not the placement outcome. This positive control used two height servos and a separate physical replay for each arm, not a learned participant or the two-process synthetic display.

The earlier **kitchen** control enrollment failed during initialization, before any controller call, and was closed without a retry. Reset qualification alone is not a completed control arm. The living-room experiment has a distinct task, actuator intervention and paired registration. No missing trial from one is filled using the other.
