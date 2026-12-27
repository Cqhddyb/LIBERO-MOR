# Is the direction bias sensitive to the cabinet orientation?

[Registration](../2026-12-27-codex-144-atlas-inward-fixtures.md) · [Roster](plan.json) · [Pilot](pilot.json) · [Evidence](admission.json)

Pair **all twelve** groups from the [original gate](../codex-143-atlas-fixture-quartets/README.md),
including its seven exclusions. The generated task definitions differ only in
cabinet yaw: instead of −π/2, use 0 on the positive-y side and π on the
negative-y side. The drawers slide inward when opened. Retain the layout,
seed, object identities, requested joint changes, instruction, cameras, robot
and controller. Verify the world slide axes and new fixture configuration.
These are geometrically different starts with new IDs. Do not select the better
version per request, count two sets of semantic goals or merge their scores.

The common screen still uses the **moving drawer**, not the cabinet, and the
rotating knob, not the stove. The candidate policy panel additionally requires
at least one visible pixel on the **specific handle mesh**, identical handle
counts across all four resets, and no pairwise contact among robot, bystander,
cabinet and stove at handover. Support from the work surface is not an error.
Visibility does not imply that a grasp is possible. A failed CPU gate would
leave camera counts unknown rather than constitute an invisible drawer.

## Measured results

| Requested operation | Target visible before | Target visible inward | Newly visible | Lost | Handle visible inward |
|---|---:|---:|---:|---:|---:|
| Open | 0/6 | 6/6 | 6 | 0 | 6/6 |
| Close | 5/6 | 6/6 | 1 | 0 | 6/6 |

All 12 matched starts retained identical initial joint values but had different
fixture configurations from the originals. All 48 CPU and 48 EGL checks passed.
None of 6,720 passive ticks satisfied either target. Each requested handle
occupied **142–222** external pixels; there were no monitored pairwise contacts
at handover. All 12 groups (48 requests) pass both screens. They cover 3 work
surfaces, 12 distinct unordered drawer–stove combinations, 24 ordered programs
and 8 distinct single operations. The repeated singles are controls, not 24
unique operations. No policy ran during this qualification. A change in yaw
also changes access geometry; it is not a camera-only intervention on a policy.

## Recount and reproduce

```sh
D=experiments/shared/codex-144-atlas-inward-fixtures
python "$D/gate144.py" --verify "$D/admission.json"
python -m unittest discover -s "$D"
```

Python 3.10+ and NumPy suffice to reconstruct both gates. For new physics use
the **same environment and 150 assets** as the original gate above, with a
new private directory and one idle GPU for EGL only. These comparison commands
are for the reference stack, not a test of cross-platform bit equality.

```sh
set -eu
D=experiments/shared/codex-144-atlas-inward-fixtures
G="$D/gate144.py"
R=$(mktemp -d)
python "$G" --run "$R" --phase pilot
python "$G" --run "$R" --phase pilot --gpu "${GPU:?select an idle device}"
python "$G" --verify "$R/pilot.json" --phase pilot
PIN=5a7e0704d6cc727596abe742a31fdb2ea8e3f2b5f5ae62e2e9a0ce7759bee121
python "$G" --run "$R" --pin "$PIN"
python "$G" --run "$R" --pin "$PIN" --gpu "$GPU"
python "$G" --verify "$R/admission.json"
python -c 'import json,sys; assert json.load(open(sys.argv[1]))==json.load(open(sys.argv[2]))' "$D/admission.json" "$R/admission.json"
```

**Active-control follow-up:** the [native panel stopped on numerical warnings](../codex-145-atlas-ordered-policy/README.md).
The passive gate above does not certify stability under model commands.
