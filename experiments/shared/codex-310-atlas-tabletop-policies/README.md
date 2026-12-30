# Cross-surface two-bin sorting: first validate the judge

[Registration](../2026-12-30-codex-310-atlas-tabletop-policies.md) · [Screened kit](../codex-307-atlas-sorting-kit/README.md) · [Plan](plan.json.gz) · [Event reader](../../../scripts/vla_diag_atlas_tabletop_policy.py) · [Paired receipts](receipt310.py)

**Four pilot resets (eight requests per policy) have been verified. No new full-panel score.** The table below counts planned requests, not successes. A layout appears twice with opposite assignments. The first pair and the next three pairs are part of the 328, not extra trials. The registration contains 656 distinct native keys across MolmoAct2 and TBD-VLA. Never rerun a key following a timeout, a failed reset, or an uncertain launch.

| Comparison set | Distinct grounded goals | Tabletop requests per model |
|---|---:|---:|
| Has at least one measured [lower-surface control](../codex-245-atlas-native-complement/README.md) | 82 | 308 |
| No measured lower-surface counterpart | 8 | 20 |
| All screened directions | 90 | 328 |

Use `groups` in the plan to align by **the exact conjunction of object–destination predicates**, not by the name of the room, a prompt substring or a short goal code. Only 64 goals have four screened tables, 20 have three and 6 have two. Keep each denominator visible. A goal covered on two of two tables is not a four-table success. Different surfaces also have different resets and optics. These data alone cannot establish zero-shot transfer or a causal effect of furniture.

## First opposite-instruction pair: real policy checks

[Joint ledger](first.json.gz) · [MolmoAct2 grant](grant-first-molmo.json) · [TBD-VLA grant](grant-first-tbd.json)

One main-table reset, two opposite assignments of a black bowl and a porcelain mug, two policies. Each of the four sessions ran 560 control ticks and passed isolated CPU replay of the complete command, state and event history. MolmoAct2 queried 112 times across two sessions (horizon 10); TBD-VLA queried 94 times (horizon 12, only eight actions used in the final block). Both policies received **identical first inputs per assignment**, including text, both views and proprioception. Within a reset the two assignments have different text. This is a technical gate, not a four-table success rate. The renderer destructors each emitted an ignored exception on both hosts. Both exited with code zero; this is not a claim of error-free renderer teardown.

```sh
D=experiments/shared/codex-310-atlas-tabletop-policies
python -B -I -S "$D/receipt310.py" first "$D/first.json.gz" --pin 5b4101eb181138241e68f5cf8eaf49249cd9192cb540d0934f90de349a3cce66
```

The public reader checks the recorded evidence, not a new physical rollout. Expect `positions: 2`, `score: null`. The four keys are spent. The grant files are historical commitments, not permission to rerun them.

## Remaining three pilot pairs: cross-table input checks

[Joint ledger](pilot_tail.json.gz) · [MolmoAct2 grant](grant-tail-molmo.json) · [TBD-VLA grant](grant-tail-tbd.json) · [Continuation check](pilot310.py)

On kitchen, living and study tables we issued only positions 2–7. Each policy used its own original checkpoint, input contract and replanning horizon. All 12 sessions passed isolated CPU replay (6,720 control ticks). There were 336 and 282 policy calls respectively. Both processes exited normally but each logged two ignored renderer teardown exceptions as in the first pair.

Across the entire pilot, 16 unique sessions completed 8,960 control ticks, with **448 and 376** policy calls. The two policies saw the same first packet for each assignment. Each policy had eight distinct first packets and four distinct initial view pairs. The remaining 320 positions per policy are separate from these eight. Technical checks do not establish success rates or generalization.

```sh
D=experiments/shared/codex-310-atlas-tabletop-policies
python -B -I -S "$D/receipt310.py" pilot_tail "$D/pilot_tail.json.gz" --pin bbcd63b2fe739c2207423e10ec71cb3d3a479b2e828f3c6e4fde492853c8e955
```

## Checking a continuation without rerunning the pilot

The remaining 320 positions per policy are four contiguous execution blocks, `[8,88)`, `[88,168)`, `[168,248)`, `[248,328)`, not four independently selected test sets. [The entry point](continue310.py) verifies both preceding policies in place before accepting **one** separately released block. It calls the original episode and isolated replay code. No automatic promotion, retry or replacement of an uncertain key is allowed. Each compact grant commits to the ordered ticket list and the prior joint ledger chain.

[The offline reader](blocks310.py) accepts trusted joint digests in order, one `--pin` per completed block, starting at block 0. With no additional digests it checks only the two pilot ledgers (`positions_per_policy: 8`, `score: null`). `assemble` requires all four blocks and preserves the original `remaining` order for the existing full-panel reader. The local fixtures in [chain tests](test_blocks310.py) and [host tests](check_blocks310.py) are synthetic, not participant trials.

## Recompute without a simulator or checkpoint

From the repository root, Python 3.10+. The last four commands require NumPy.

```sh
D=experiments/shared/codex-310-atlas-tabletop-policies
python -B -I -S "$D/plan310.py"
python -B -I -S "$D/events310.py"
python -B -I -S "$D/blocks310.py"
python -B -I -S -m unittest discover -s "$D"
python -B -I "$D/events310.py" --numpy
python -B -I "$D/checks310.py"
python -B -I "$D/check_pilot310.py"
python -B -I "$D/check_blocks310.py"
```

[The counter audit](events310.py) uses all 350 physical **control** sequences from [267](../codex-267-atlas-tabletop-witness/README.md), including the 22 directions outside the screened kit. The two legacy readers and the tabletop scorer agree on the shared event fields. 339 controls finished strictly and with transport evidence; 328 belong to a pair with both directions confirmed. The control sequences are not predictions. The extra NumPy check verifies the historical event vocabulary only; neither reference surface is used to reset a table.

## Score an evaluator packet

Use a trusted ID from the verified 307 index; `packet.json` contains only `request` and `streams`. For an example take `physical.streams` of the first record in [267 pilot](../codex-267-atlas-tabletop-witness/pilot.json) and use the first request ID. Run:

```sh
python -B -I -S scripts/vla_diag_atlas_tabletop_policy.py --request "$REQUEST" packet.json
```

`streams.atoms` has four strings `ap,ar,bp,br` with predicate (bit 0) and direct support (bit 1). `streams.fingers` maps each of the five instance names to a two-finger mask string. Each string has 560 digits. `streams.collateral` records robot-contact ticks and maximum displacement and rotation for the one bystander, including motion without direct finger contact. Never derive the latter from finger masks alone.

- Strict: both requested predicates and no observed finger contact for the last ten ticks. The first ten-tick confirmation, survival through the following 20 ticks **if observed**, and loss by the end are distinct. A late confirmation can have `strict20: null`.
- Low impact (`tolerant`): both final predicates, targets released over the last ten ticks, at most two bystander robot-contact ticks, at most 10 mm and 10° of bystander motion. It can pass a brief brush or reject a large displacement that strict misses. Report both rates, not a union.
- Each target also has its own first and terminal ten-tick **directly supported**, released placement. Neither these events nor the joint placement score implies a particular grasp or a transport witness.

The event reader does not authenticate the origin of arbitrary supplied logs. In the [registered host](run310.py) the policy gets only the instruction, two RGB views and declared proprioception. The host checks the first input before and after one direct view comparison, then checks the bytes actually sent. It binds the full float32 action prefix, blocked time, wall and simulation clocks, and independent CPU replay. The initial host only admits the first pair. Later batches use separate entry points and grants; the public registration is not such a grant.

## What is weighted equally?

Run `python -B -I -S experiments/shared/codex-310-atlas-tabletop-policies/card310.py` to verify the 106 lower-surface reference requests per policy. This does not load a tabletop trial. The [full reader](card310.py) requires a verified joint ledger and its separately trusted digest; it refuses a pilot-only score. The top level must contain `first`, `pilot_tail` and `remaining` with both `molmo` and `tbd` arrays in registered order.

For each goal, first average its success indicators over its admitted surfaces. For the historical comparison, subtract the corresponding lower-surface average **for that same goal** and average those 82 differences. A goal measured on two tables has the same weight as a goal measured on four. This is neither per-request SR nor the fraction that succeeds on every table. An unseen reference is not a failure. The paired comparison is descriptive: there is no one-to-one correspondence between physical resets on different surfaces.
