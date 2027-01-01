# Process quartets for trusted evaluators, not policies

Python 3.10+ standard library. Verify the ZIP SHA-256 separately before extraction. Run inside the verified directory:

```sh
python -B -I -S vla_diag_process_quartets.py --pin CATALOG_PIN list
EXAMPLES
python -B -I -S vla_diag_process_quartets.py --pin CATALOG_PIN export 438-00 private-input
```

Panel 410 orders A once, A twice, B once, B twice. Panel 438 orders A low, A high, B low, B high, with lifts of 6 or 12 cm relative to the object's starting height. Each qualification example contains four positive executions and **one** idle execution judged four ways. Staying in the nominal zones is not completing the task. Export creates a new directory with four BDDLs and `bindings.json`. Never pass the task files, IDs, digests, geometry or masks to a policy.

## Collect your own measurements

For each role reset independently with the same listed seed and 30 neutral settling ticks. Check the actual reset, final state, two camera hashes, segmentation and visibility against the registered `screen` digest. Never copy expected fields as measurements. The policy sees only text, the camera pair and permitted proprioception. Run all 280 ticks at 20 Hz in the original seven-channel OSC interface; do not terminate on simulator reward. This kit does not simulate or actuate. See `docs/vla_diag_rua_start.md` and qualification directories 410 and 438 in the source repository for collection details.

After each tick the trusted host concatenates seven fields into 18 integers:

1. For A, B and the bystander, `dx,dy,dz,angle` from their own initial poses in micrometers and millidegrees (shortest full quaternion angle).
2. Robot contact mask: one bit per object, A least significant.
3. Finger contact mask: two bits per object, left 1 and right 2.
4. Original support contact mask.
5. Nominal goal-region mask.
6. Any contact between objects, 0 or 1.
7. TCP clearance in micrometers relative to the highest initial collision top. **410 uses A and B only; 438 uses all three.**

Write a separate `receipt.json` following the `active` object in the example. Include `catalog` digest, `group` ID, `actor` digest of the policy and configuration, and `rows` in order. Each of the four rows contains its `binding`, the same `actor`, `sim_us=14000000`, and `signals`. Hash `json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False).encode('ascii')` with SHA-256. Keep `RECEIPT_PIN` and `ACTOR_PIN` independently.

```sh
python -B -I -S vla_diag_process_quartets.py --pin CATALOG_PIN score 438-00 receipt.json RECEIPT_PIN ACTOR_PIN
```

`strict` counts correct executions out of four. `completed` is the alternative, if any, that the trace strictly realized; `null` is not a language diagnosis. `nominal20` tests zones only. Report panels separately. Digests check binding, not authenticity. The host still has to audit actual delivery and independent physics replay. Examples and self-supplied signals are not certified policy scores.
