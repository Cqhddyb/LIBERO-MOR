# Which part of a two-goal instruction is difficult?

[Protocol](../2026-12-28-codex-174-atlas-molmo-components.md) · [Roster](plan.json) · [External policy adapter](../../../benchmark_plugins/molmoact2.py) · [Second-policy comparison](../../../scripts/vla_diag_atlas_paired_components.py) · [Card](card.json)

Give each policy **six independent resets of each shared start**: reset independently
for each of four single requests and two assignments of the same two objects to
different receivers. The dual task is one sentence, not a sequence of hints.
The original [TBD-VLA panel](../codex-172-atlas-component-controls/README.md)
and MolmoAct2 share 89 layouts and their reset traces, handover states, front
and wrist images. There are four workspaces. These 534 additional policy
measurements add **no** new starts or goals to the union of clean native requests.

## Recount or compare two other policies

From the repository root with Python 3.10+, NumPy and Pillow. No policy,
simulator or GPU is required to validate the published receipts. Use fresh
output directories for `--export`.

```sh
python experiments/shared/codex-174-atlas-molmo-components/card174.py
python -m unittest discover -s experiments/shared/codex-174-atlas-molmo-components
python experiments/shared/codex-172-atlas-component-controls/card172.py --export first
python experiments/shared/codex-174-atlas-molmo-components/card174.py --export second
python scripts/vla_diag_atlas_paired_components.py --first first/plan.json e201eda6ade8187a27f990dac1b5e65c1db16438be81b0c9623e4032cac7b5b2 first/results.json --second second/plan.json 92dcf29312d6d6828a0e11a48ba97259ef35c170efdc1fbb639ed8beaf9a989e second/results.json
```

For your policies, follow the [six-request contract](../codex-172-atlas-component-controls/README.md#score-your-own-policy)
separately. Supply each pinned plan, its **independently recorded** digest,
and the corresponding verified results. A missing request withholds the
aggregate (exit 2); do not infer a failure or reissue an unresolved action.
The comparison rejects different reset seeds, physical starts or cameras.
It does not require different models to have identical response fingerprints.
It requires **each** model's two single controls and its joint trial to use
one verified response profile. `layer_counts` keeps mismatches and unknowns.

Read `scores.common.paired` as tables, **first policy in rows, second in
columns**. `independent_pass_count` is ordered 0, 1, 2; the two binary tables
are ordered fail, pass. `joint_pass` uses all common sentences; to find joint
success **conditional** on both single controls succeeding, read the
`single_passes: 2` stratum under each policy. The two policies may have
*different* eligible sentences. A rate of `null` means no opportunity.
Sentences sharing a start are not independent. A component success is not a
promise that the policy will also succeed with a second target.

The physical [runner](run174.py) uses the original MolmoAct2-LIBERO weights,
BF16, ten denoising steps and ten applied actions per fresh query. It verifies
[synthetic responses](profile.json) for every session. The full budget is 280
steps per single, 560 per joint request at 20 Hz lockstep. The two native
policies have different replanning intervals. Clocks are summed controller
intervals, not deployment throughput, and omit setup and replay. The private
CPU replay compared actions, states, physical judgments and reconstructed
clocks. Public files permit a consistency check and independent recount, not
re-rendering the original movies or authenticating a third-party submission.

## Result: identical joint SR, different partial progress

On the common 162 sentences (81 starts), **both policies scored 0/162 strict**.
But on 22 sentences TBD-VLA ended with one requested object correctly placed
and released, versus 53 for MolmoAct2. The table counts sentences, not objects:

| Requested objects locally in place at the end | Molmo: 0 | Molmo: 1 | Molmo: 2 |
|---|---:|---:|---:|
| TBD: 0 | 100 | 40 | 0 |
| TBD: 1 | 9 | 13 | 0 |
| TBD: 2 | 0 | 0 | 0 |

For each assignment the local check requires ten consecutive final ticks
of its native predicate, direct support and no finger contact on that target.
It does not enforce the other target or the full global contact rule. The
one-object outcomes are diagnostic evidence, **not partial-credit successes**.
This descriptive table uses already recorded `retained` fields. To reproduce
it after exporting the two panels above:

```python
from collections import Counter
import json
from pathlib import Path

def matched(number, section):
    path = next(Path('experiments/shared').glob(f'codex-{number}-*/card.json'))
    rows = json.loads(path.read_bytes())['scores'][section]['sentences']
    return {(r['scene'], r['init'], r['goal']): sum(r['retained'])
            for r in rows if r['layer'] == 'matched'}

first, second = matched(172, 'comparison'), matched(174, 'component')
common = first.keys() & second.keys()
assert len(common) == 162
print(Counter((first[k], second[k]) for k in common))
```

| Independent strict successes per sentence | 0 | 1 | 2 | Joint strict given 2 |
|---|---:|---:|---:|---:|
| TBD-VLA, common panel | 128 | 33 | 1 | 0/1 |
| MolmoAct2, common panel | 87 | 69 | 6 | 0/6 |
| MolmoAct2, all 178 | 96 | 76 | 6 | 0/6 |

**No sentence** had two independent strict passes for *both* policies.
There is therefore no matched estimate of which policy better combines two
independently achieved tasks. Fifteen sentences from different response
profiles within TBD and one with incomplete profile evidence remain visible
outside the common panel. All 178 are matched internally for MolmoAct2.
On its six eligible sentences, three ended with one local placement and
three with neither. Attributing the joint floor solely to composition,
training exposure or architecture would overstate these data.

## Full MolmoAct2 ledger

| Requests | n | Stable grasp | Ever strict | Strict | Tolerant | First pass | Lost / ever | Strict20 / followed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Single | 356 | 209 | 97 | 88 | 88 | 29 | 9/97 | 91/93 |
| Dual | 178 | 155 | 0 | 0 | 0 | 0 | NA | NA |

Among single requests, strict and tolerant **both count 88 but share only
84 successes**. Four met each rule alone. Of the 88 tolerant successes,
55 involved extra closes, 18 a regrasp and one a light contact. These tags
overlap. Tolerant requires release and a sustained goal with limited impact on
bystanders (at most two contact ticks in union, 10 mm and 10 degrees). Strict
requires the goal and no monitored finger contact in the last ten ticks.
Strict20 checks the follow-up after first success, not the final result.

| Single requests | n | Strict | Tolerant | First pass | Lost / ever |
|---|---:|---:|---:|---:|---:|
| Kitchen | 92 | 24 | 25 | 13 | 5/29 |
| Living | 88 | 11 | 12 | 0 | 1/12 |
| Main | 88 | 20 | 20 | 10 | 3/23 |
| Study | 88 | 33 | 31 | 6 | 0/33 |

| Requests | Steps | Policy calls | Simulated s | Wall s | Blocked s |
|---|---:|---:|---:|---:|---:|
| Single | 99,680 | 9,968 | 4,984 | 8,593.78 | 6,867.61 |
| Dual | 99,680 | 9,968 | 4,984 | 8,681.66 | 6,866.36 |

[First six](pilot.json) and eight disjoint groups of 66:
[0](shard0.json.gz), [1](shard1.json.gz), [2](shard2.json.gz), [3](shard3.json.gz),
[4](shard4.json.gz), [5](shard5.json.gz), [6](shard6.json.gz), [7](shard7.json.gz).
