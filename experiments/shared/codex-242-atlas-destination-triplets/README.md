# Three instructions at the same physical start

[Design and limitations](../2026-12-29-codex-242-atlas-destination-triplets.md) · [Pilot](pilot.json) · [Scorer](../../../scripts/vla_diag_destination_triplets.py) · [Independent counter](independent242.py)

Change **one object's destination** and keep the other fixed. A and B are object slots, not a required action order. `p` is the plate. `r` is the second receiver in that scene, either the basket or wooden tray. Each start has exactly three requests:

| Request | A | B |
|---|---|---|
| `ap-br` | plate | second receiver |
| `ar-bp` | second receiver | plate |
| `ar-br` | second receiver | second receiver |

Compare the first and third requests for A, and the second and third for B. The shared run contributes to both contrasts; the unit is a **start**, not two independent examples. The comparison changes physical difficulty as well as the instruction. A switch is not proof of reasoning; no switch is not proof of ignoring language.

## Evaluate another policy

Use Python 3.10 or later. No ML libraries or GPU are needed to export or verify the kit. To evaluate an actual model you also need the simulator, assets and your normal policy adapter. Do not give evaluation metadata, reset proofs, hidden state or event streams to the policy.

```sh
D=experiments/shared/codex-242-atlas-destination-triplets
python -B -I -S "$D/card242.py" pilot --out pilot.zip
python -m zipfile -e pilot.zip pilot
cd pilot
python -B -I -S kit/verify_native.py kit --pin a0b577bdefa7f73eacae7f0a6a34ae54937f4671b20837f0c41680b1225429af
```

Run the verifier only from a trusted copy. Check the archive SHA-256 from the published card before extraction. The kit contains the episode BDDL files, evaluator metadata, verifier and scorer. Verification of files alone is **not** a run.

1. Use a single fixed checkpoint, adapter, reset seed and control schedule for all three requests. Reset to the registered start each time. Use the [native reset and observation contract](../codex-236-atlas-native-start-kit/README.md#build-and-check) and call `verify_native.capture` on the real reset history and both raw camera images. Compare with `verify_native.admit` before issuing the first policy call. Do not copy the expected fields as observations.
2. Execute 560 control ticks at 20 Hz in lockstep. Use a separate evaluator to observe all four object–destination combinations every tick, even the unrequested ones. Record `atoms` as four strings (`ap`, `ar`, `bp`, `br`) of exactly 560 digits. Each digit is the sum of **1** for a true native predicate, **2** for direct support contact with this receiver, **4** for finger contact with this object. The finger bit must agree across the two destinations of an object. Missing ticks cannot be encoded as zero.
3. Write a JSON array of `{ "request": <request_id>, "actual": <capture output>, "atoms": <four strings> }`, one row per request, in any order, outside `kit/`. Check independent physical replay separately. The reader checks identity and consistency, not the honesty of the simulator. Run from the extracted directory:

```sh
python -B -I -S vla_diag_destination_triplets.py kit --pin a0b577bdefa7f73eacae7f0a6a34ae54937f4671b20837f0c41680b1225429af --ledger measured.json
```

## Interpret the output

A local placement requires the last ten digits to be `3`: the predicate, direct support and no finger on **this** object. For the changed object, `follows` means plate in the split request and second receiver in the shared request. `same_plate`, `same_receiver` and `reverse` also require an unambiguous local placement in both. `both` or `neither` on either side is `unresolved`. `unresolved_contact` reports whether the fingers ever touched the changed object on both, only one, or neither run. A touch need not be a grasp or intentional. `fixed` compares the other object's unambiguous placement in the unchanged destination across runs, **not** continuous retention over time. Joint success, collateral effects and [what happens after the first placement](../codex-241-atlas-second-target/README.md) are separate measures.

The pilot uses the first two historically matched starts, not additional rollouts. Its six requests are wiring checks. The [earlier split panels](../codex-191-atlas-low-second-policy/README.md) and [shared panel](../codex-222-atlas-pack-policies/README.md) were already known when this analysis was designed. The other 42 shared requests lack matching native split controls and do not become failures.
