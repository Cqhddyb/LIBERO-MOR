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

## Results: only one strict opportunity, not 178

[Full diagnostic card](card.json) · [Opportunity checks](test_evidence172.py)

TBD-VLA did not complete any of the 178 full sentences under the strict or
tolerant rule. But **only one** had two independent strict successes on the
same start and response profile. In 128/162 matched sentences neither
component succeeded strictly on its own. This panel cannot support a general
claim that the policy knows the skills but fails to compose them.

| Response profile vs. dual | Sentences | Neither strict | One strict | Both strict | Joint strict given both |
|---|---:|---:|---:|---:|---:|
| Both matched | 162 | 128 | 33 | 1 | 0/1 |
| Different | 15 | 11 | 4 | 0 | NA |
| At least one unknown | 1 | 1 | 0 | 0 | NA |

The matched stratum spans 81 starts, 79 new and two historical. Under the
tolerant rule its 0/1/2 counts are 121/40/1. Under **local placement** they
are 120/42/0. In the sole strict case, cream cheese on a plate and a black
bowl in a wooden tray, the bowl satisfied the native predicate throughout
the final window but had direct support for only the last eight ticks
(`1133333333`). Do not reinterpret a native pass as ten ticks of support.
The local conditional rate has **no denominator**. Across 324 matched
components, 13 finished in place in both contexts, 29 only when requested
alone, 9 only in the full sentence and 273 in neither. These are matched
observations, not independent trials or evidence of training exposure.

### New single requests only

| Workspace | Trials | Grasp | Ever strict | Terminal strict | Tolerant | First pass | Lost / ever | Strict20 / followed | Other run ≥3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Kitchen | 84 | 39 | 21 | 15 | 18 | 7 | 6/21 | 18/20 | 36 |
| Living | 84 | 12 | 2 | 2 | 2 | 2 | 0/2 | 2/2 | 52 |
| Main | 72 | 44 | 18 | 10 | 14 | 2 | 8/18 | 17/17 | 25 |
| Study | 76 | 15 | 7 | 6 | 6 | 3 | 1/7 | 6/7 | 39 |
| Total | 316 | 110 | 48 | 33 | 40 | 14 | 15/48 | 43/46 | 152 |

Strict and tolerant agree on 32 successes. One passed strict only and eight
passed tolerant only. Of the 40 tolerant successes, 23 included an extra close
and 12 included a regrasp; these subsets overlap. A successful 20-tick
follow-up need not last through the end. Two first strict windows occurred
too late for follow-up. The per-trial clocks below sum 88,480 ticks and
7,584 calls; all 316 command streams passed independent CPU replay and the
device checks at their boundaries. These checks do not certify every instant.

| Workspace | Simulated s | Control wall s | Blocked s | Extra close | Regrasp |
|---|---:|---:|---:|---:|---:|
| Kitchen | 1,176 | 948.96 | 519.33 | 52 | 19 |
| Living | 1,176 | 914.40 | 516.98 | 56 | 5 |
| Main | 1,008 | 806.77 | 443.35 | 57 | 24 |
| Study | 1,064 | 812.32 | 467.54 | 28 | 7 |
| Total | 4,424 | 3,482.45 | 1,947.20 | 193 | 55 |

### Coverage after deduplication

The earlier inventory had 274 distinct clean native requests. Adding only
missing singles yields **590** (412 single, 178 dual), 610 model–request
records counting the 20 shared with SmolVLA. Graph-specific tasks increased
from 258 to **574**. Counts of workspaces (4), object graphs (99), starts
(103) and semantic goals (208) **did not increase**. The other 4,810 parser
requests include inadmissible starts. They are not measured failures or
a queue of executable tests. The existing Core and sealed tasks are unchanged.
