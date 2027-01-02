# Can the supervisor still correct a disturbed carry?

A change to the delegated action interface can change the **problem seen at hand-back**. Before blaming a supervisor, check the success of both available continuations at each site. A command difference, a changed physical path and a changed choice of successful actions are three different observations.

## Matched intervention

- Four qualified starts × four requests × two interruption lengths = **32 sites**, not 32 independent scenes. These are development controls for the same geometric skill, not a new policy, a leaderboard or an independent holdout.
- The native pair at each site is from [476](../codex-476-rua-carry-compensation/README.md), not reissued. For each of the three candidate interfaces, only XY in the two delegated blocks `[125,145)` is transformed. The actuator then loses XY for 2 or 9 ticks beginning at 129. All ticks are zero-based. The interface in [493](../codex-493-rua-carry-interface-factorial/README.md) instead covered seven full blocks with no outage; do not subtract its scores as a matched disturbance effect.
- After 146 commands, either continue or replace XY at 146–153 with the original skill's XY at 129–136. Both continuations were executed from the same initial condition, with matching states through the choice. The suffix for a given continuation is identical across adapters. Commands outside XY, including the gripper, are unchanged. Candidate vs native observations **after** the adapter need not agree. No old model answers were reused.
- The admissible carry requires an ordered lift, sustained directional waypoint (65–95 mm for ≥20 consecutive ticks), return and stable release. Strict and tolerant share the safety checks; tolerant permits a regrasp and at most two bystander-contact ticks. The nominal last 20 checks only the original zone predicate. See [exact judge](../../../scripts/vla_diag_atlas_relational_carry.py). Object progress at hand-back is projected between ticks 125 and 146, not measured hand displacement or the trajectory peak.

## Finding: endpoint agreement hid opposite requirements

192 new command streams completed with separate full replays (53,760 ticks per pass). The 64 previously measured native continuations are reused. Every row has **the same 32 sites**. The observed strict and tolerant opportunity matrices agree. Counts below are strict.

| Interface before hand-back | Always continue | Always patch | Either can work¹ | Changed opportunity set vs native | Paired change in object progress, mm |
|---|---:|---:|---:|---:|---:|
| Native | 16 | 16 | 32 | 0 | 0 |
| Per-tick 255 levels | 16 | 16 | 32 | 0 | −0.229 to +0.333 |
| Ten-tick mean | 16 | 16 | 32 | 0 | +1.008 to +2.396 |
| Mean then 255 levels | 16 | 16 | 32 | 0 | +0.577 to +2.776 |

¹ **At least one** of the two choices works. At no site do **both** work under strict or tolerant scoring. The two-tick interruption always requires continuing (16/16); the nine-tick interruption always requires patching (16/16). Consequently, a constant answer passes 16/32 but solves both disturbances on **0/16 requests**. The native hindsight choice remains feasible on 32/32 sites for every adapter. It is not a measured supervisor.

The nominal zone check instead accepts both options at every site (64/64 branches per interface). It misses **all** the distinctions above. Each alternative adapter changed projected object progress at all 32 sites, but none moved an observation across 65 mm. Every unsuccessful branch had a corridor violation; none of the branches lost the raised object. These controls do not show that the adapters are transparent or that two models would give the same answer on changed imagery. Do not generalize the lack of choice flips beyond these disturbances and this skill.

**Check your own interface:** [portable ledger, synthetic example and CLI](portable.md). [Round-trip](roundtrip494.py) all nine measured adapter/grade comparisons through that ledger without reissuing any actions.

## Reproduce

From the repository root use Python 3.10+ standard library, no simulator or private data:

```sh
python -B -I -S scripts/vla_diag_rua.py example carry-interface --text
python -B -I -S scripts/vla_diag_rua.py example delegation-headroom --text
python -B -I -S experiments/shared/codex-494-rua-delegation-headroom/roundtrip494.py
```

[Registration](../2027-01-02-codex-494-rua-delegation-headroom.md) · [Action commitments](plan.json) · [Physical projection](evidence.json.gz) · [Per-site grades and transition matrices](summary.json) · [Independent set recount](audit494.py). The public reader checks commitments, branch identities, motion and replay receipts, agreement between two path judges and an independent opportunity recount. It does not re-simulate or recover private action streams.
