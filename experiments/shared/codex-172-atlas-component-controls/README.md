# Can a policy combine two goals it achieved independently?

[Registration and execution log](../2026-12-28-codex-172-atlas-component-controls.md) · [New requests](plan.json) · [Scorer for other models](../../../scripts/vla_diag_atlas_components.py) · [Source inventory](../codex-140-atlas-native-coverage/README.md) · [Dual tasks](../codex-121-atlas-dual-transfer/README.md)

For one layout, give the policy **six separate requests**. Four ask it to move
one of two objects to one of two destinations. Two ask it to move both objects,
exchanging destinations between sentences. `ap-br` requests A on the plate and
B in the other receiver; `ar-bp` requests the reverse. No order of execution
is prescribed. Each request resets the simulator and policy. The four singles
are not a plan, hints for the policy or four attempts at a dual task.

## Try the public scorer

Use Python 3.10+ and NumPy from the repository root. This small, complete
example exports the original two dual receipts and their four new controls.
Use a **new directory**. No model, GPU or simulator is needed.

```sh
python experiments/shared/codex-172-atlas-component-controls/card172.py --example example-six
python scripts/vla_diag_atlas_components.py --plan example-six/plan.json --pin f80b1dbe2ba6a8bbe232f2fe86319e7ae02befd145489cab32df86e6e2920028 --results example-six/results.json
```

In `scores.by_layer.matched.strata.strict`, look at `single_passes: 2` first.
`joint_pass` counts strict joint successes (`n`) over sentences with two
independent strict successes (`d`). **In the example `d=0`**, so `rate=null`:
the joint failures here do not establish a failure to combine two demonstrated
skills. The 0 and 1 rows show how often the single controls already fall short.
`retained_local` in each row counts how many of those sentences ended with
zero, one or two requested objects in place. `scores.sentences` retains each
assignment, single flags in sentence order, final retention and joint outcomes.

### Score your own policy

1. Use the [Atlas compiler](../codex-031-atlas/README.md) and the same clean
   six requests per admitted layout. Freeze the example plan structure **before**
   testing. Replace the model identity (weights SHA-256 or independently pinned
   40-character revision, adapter SHA-256 and integer reset seed), executed
   chunk size `horizon`, and `starts`. Keep a trusted copy of the plan digest
   `sha256(vla_diag_atlas.canonical(plan).encode('utf8')).hexdigest()` separately
   from results. The scorer does not authenticate submitted weights.
2. At each start bind the reset trajectory (`trace`), exact `handover` state,
   both initial RGB digests and the policy's separately checked response-profile
   digests per assignment. Use real measurements, not dummy IDs. The reference
   [execution gate](run172.py) checks actual observations before policy inference.
   These fields, scene metadata and judgments belong only to the evaluator.
3. Use the [native session](../../../scripts/vla_diag_atlas_session.py), no
   early stop, 20 Hz lockstep, 280 ticks per single and 560 per dual. Record
   actual query ticks, waits, physical observations and separate independent CPU
   action replays. Do not reuse the example's checkpoint, proof or replay identity.
   Each `results.json` row is `{proof, result}`; use the verified `trace`,
   `handover`, `rgb`, `profile` for that execution and the clean Atlas result
   including its trial key, online clock and replay digest. Bind `plan_sha256`
   at the top level. `components.index(plan,pin)` gives the expected keys.
4. Run the same CLI with your own files and trusted pin. It verifies the
   supplied bindings and consistency, **not** the private replay. A duplicate,
   unexpected key, mismatched handover, changed response profile or incompatible
   clock is rejected. An absent row gives exit 2, a missing-key list and no
   aggregate. Never resubmit an uncertain action based on a missing score.

## Interpret the columns

- `strict`: the full goal holds and there is no monitored finger contact for
  the final ten ticks. `tolerant`: the goal holds, targets are released and
  bystanders sustain at most two contact ticks in union, at most 10 mm motion
  and at most 10° change of the up axis. Neither verdict implies the other.
  On a single task, the unused object and receiver are bystanders. On a dual
  task, both are relevant. This changes the scope of the collateral check.
- `local` uses the **same** object-level check on both sides: the requested
  predicate, direct support and no finger contact with that target for the
  last ten ticks. It does not certify global hygiene. `both`, `only_single`,
  `only_joint`, `neither` compare each requested component in isolation and
  within the full sentence. `ever_separate_only` and `ever_joint` look anywhere
  in the dual trace, not just at the endpoint. They require ten-tick windows.
- Use the `matched` stratum for comparisons. `different` means a response
  digest differs, `unknown` means at least one is missing. Equal digests on a
  synthetic check do not prove identical latencies or responses on all inputs.
  Count unique starts, not independent samples per sentence or goal.
- The two single requests each get a fresh start, while the full sentence
  gets one continuous rollout. These are observed comparisons, not a causal
  separation of planning, training coverage, memory or architecture. One miss
  does not prove inability. Nothing here establishes training-set novelty.

## Recount the registered panel

```sh
python -m unittest discover -s experiments/shared/codex-172-atlas-component-controls
python experiments/shared/codex-172-atlas-component-controls/card172.py
```

The [recount](card172.py) rechecks 031, 110, 121 and 140 before using any
historical controls. The original 40 controls cover 10 of the 89 admitted
starts. The other 79 starts require 316 new single requests: four in the
pilot, then six partitions of 52. The full comparison has 534 requests,
not 534 new trials. Its derived six-request plan digest is
`e201eda6ade8187a27f990dac1b5e65c1db16438be81b0c9623e4032cac7b5b2`.
While any partition is missing the recount exits 2 with no score. After
completion use `--export NEW_DIRECTORY` to reproduce the scorer input. The
new-only event rates use `yes` over `n`; follow-up and loss use only trials
with an opportunity. All clocks exclude startup, reset and independent replay.
Summed control-loop wall time is not batch elapsed time or deployment Pace.
