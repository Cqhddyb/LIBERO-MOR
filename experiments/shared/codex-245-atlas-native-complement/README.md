# Which native two-object requests are still missing?

[Registration](../2026-12-29-codex-245-atlas-native-complement.md) · [Four-input pilot](pilot.json) · [Input schedule](plan.json) · [Completed 484](../codex-244-atlas-joint-breadth/README.md) · [All 680 designs](../codex-231-atlas-joint-catalog/README.md)

**No rollout is authorized by this manifest.** It checks that the inputs have prior witnesses and matching state and camera records. It reserves names, not devices. It does not certify a policy's runtime, its actual inputs, or any new success rate.

| Missing requests | Paired starts | Already in the 484 under another goal | Requests on coffee table / floor | Distinct conjunctions | Added conjunctions |
|---|---:|---:|---:|---:|---:|
| Plate and second receiver, both assignments | 42 | 42 | 4 / 80 | 82 | 0 |
| Wooden tray and basket, both assignments | 53 | 0 | 26 / 80 | 82 | 82 |

All 42 low split starts already have one same-receiver request. The two assignment changes do not grant a new start. In contrast, 53 two-bin starts would add 82 new joint goals. The 190 requests have **380 distinct unissued keys** for the two registered profiles. The six earlier camera exclusions remain excluded. Do not report results for 674 or 680 requests from a registration.

* Keep the exact conjunction. In a plate task `p` means **on the plate**; in a sorting task `p` means **in the wooden tray**, `r` means **in the basket**. Use the compiled instance names and regions. The [plate-only breadth scorer](../../../scripts/vla_diag_atlas_joint_breadth.py) rejects a two-bin task by design.
* Recheck both rendered views and the 30-step reset at the policy host before any action. An old camera digest is not evidence of a newly measured input. Independent replay, 20 Hz lockstep, a 560-tick cap and separate action and wall-clock accounting remain necessary. Do not issue any pending or previously attempted key again.
* The two workspaces have unequal geometric eligibility. These are not a random sample or an OOD guarantee. Compare workspace changes only for matched physical goals.

Check the archived inputs, including a separate BDDL parse and the previous 484-request union, without starting any policy or simulator (Python 3.10+, standard library):

```sh
D=experiments/shared/codex-245-atlas-native-complement
python -B -I -S "$D/plan245.py" full
python -B -I -S -m unittest discover -s "$D"
```

Canonical input digest, excluding a trailing newline: `ebf728d7b3e16e53f80accfc3baf739f2aa0150e82849cdcba707c428430c821`.
