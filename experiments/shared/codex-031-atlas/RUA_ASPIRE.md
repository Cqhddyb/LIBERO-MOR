# Atlas RUA: ASPIRE-inspired lifecycle profile

This profile is an adapter contract for the Atlas benchmark. It is not the
official ASPIRE implementation and it does not produce official RoboRSIBench
scores. It borrows the useful lifecycle split from the RoboRSIBench ASPIRE
adapter while keeping the benchmark's own physical verifier and evidence
boundary.

## What is reused

| ASPIRE-shaped idea | Atlas profile |
| --- | --- |
| Playground and Exam are different phases | playground permits append, revise, repeat, read_skill, done, and give_up; exam permits only append, read_skill, done, and give_up. |
| A worker acts in bounded chunks | The worker emits a bounded declarative segment. The host validates and executes an append incrementally in the current scene. |
| Revision replays the program | A Playground revise resets the executor and replays every current segment, charging the replayed control steps. |
| Observation and errors return after execution | Each execution response contains an observation, an error field, executed steps, and remaining budget. |
| Skills are frozen before Exam | Skills are read-only content-addressed entries. A read is recorded; delivery alone is not evidence of behavioral use. |
| Autonomous declaration is separate from Check | done is only a declaration. The evaluator computes autonomous_success from done plus an independent Check. |

## What is intentionally not reused

- No arbitrary Python or generated program is executed.
- No simulator, scorer, hidden label, receipt file, or model gateway is handed to
  a worker.
- No ASPIRE/BEHAVIOR-1K task, official runtime, or official score is imported.
- The profile's synthetic executor is only a protocol regression fixture; it is
  not an experiment result and adds no physical trajectory.

## ASPIRE-compatible external policy boundary (AT09z)

The compatibility layer in `aspire_compat.py` is deliberately narrower than
the external RoboRSIBench runtime. It consumes a path-independent manifest for
an external policy tree containing `policy.py`, `ports.json`, the two role
prompts, and `upstream/REVISION`. The entrypoint must declare
`Policy(BasePolicy)`, but Atlas does not import or execute that class.

The manifest also pins the host-authorized observation keys, service ports,
upstream revision, adapter revision and file digests. `FrozenSkills` freezes
content-addressed skills before Exam and records every actual read with its
phase and frame. `validate_usage` keeps `by_source.gateway` and
`by_source.policy` disjoint so one inference cannot be billed twice.

Run the no-score boundary gate:

    python scripts/vla_diag_atlas_aspire_compat.py plan
    python scripts/vla_diag_atlas_aspire_compat.py self-test
    python -m unittest experiments/shared/codex-031-atlas/test_aspire_compat.py

For a real external policy directory, generate a manifest only after the
policy tree, ports and pinned upstream revision have been reviewed:

    python scripts/vla_diag_atlas_aspire_compat.py manifest \
      --policy PATH_TO_POLICY \
      --upstream-revision fa00f0e \
      --adapter-revision ADAPTER_REVISION

This gate is not official ASPIRE compatibility, does not start service
processes, and produces no physical trials or model score. A real worker must
still pass a separate no-score IPC gate, then a trusted-host physical
Playground-to-Exam pilot with an independent replay receipt.

## Run the contract gate

From the repository root:

    python scripts/vla_diag_atlas_aspire.py plan
    python scripts/vla_diag_atlas_aspire.py self-test
    python -m unittest experiments/shared/codex-031-atlas/test_aspire_profile.py

The next real RUA adapter should implement the same JSONL contract around a
trusted Atlas host. It must pass the synthetic gate, then a no-score IPC gate,
then an independently replayable physical pilot. Its results stay in a RUA
table and never enter the native VLA leaderboard.
