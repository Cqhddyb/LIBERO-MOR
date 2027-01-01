# 475 · Did the object take the requested route?

All four instructions at a start share the same physical scene, first two views and terminal predicates. Only the language changes: choose A or B, then carry it **toward or away from the other object**. A vertical lift and doing nothing are separate controls. The reference controller has privileged information. It is a feasibility witness, not a model submission. The other three labels per trajectory are regrades, not additional trials.

At 20 Hz, the commanded path is to lift 7 cm, move horizontally 8 cm along the line through the settled objects, dwell for 20 consecutive ticks, return above the original location, lower, release and withdraw. A single grasp interval must contain the ordered milestones. The [tick judge](../../../scripts/vla_diag_atlas_relational_carry.py) and [interval judge](audit475.py) check the 280 post-action samples, not continuous time between samples. Neither the last frame nor a privileged success flag suffices.

Strict requires one qualifying grasp and no bystander touch. Tolerant permits another grasp and up to two bystander touch ticks; it still rejects a high drop, object-object contact, loss of bystander support, bystander displacement over 5 mm or rotation over 5 degrees, route violations or a failed final 20-tick window. A finish that is later lost is reported separately. Nominal only checks the three original goal regions over the last 20 ticks.

## Closed qualification

| Executed control | Runs | Nominal last 20 | Strict under the intended instruction | Strict under other instructions |
|---|---:|---:|---:|---:|
| A/B × toward/away | 64 | 64 | 64/64 | 0/192 |
| A vertical lift only | 16 | 16 | — | 0/64 |
| Idle | 16 | 16 | — | 0/64 |

Tolerant gives the same matrix. The vertical arm passed its own vertical witness 16/16. All 64 active runs held for 33 successive ticks, with peak forward travel 80.861–81.965 mm; none lost the final hold. Each of the 96 physical trials has an independent no-render replay receipt (26,880 ticks per pass). All 16 starts qualified, representing 64 requests on four existing work surfaces and eight named relational meanings, not 64 distinct skills or rooms.

From the repository root, Python 3.10+ (standard library):

```sh
python -B -I -S experiments/shared/codex-475-atlas-relational-carry/report475.py --expect 7871f15fc974843918601b461e029a108e8aad1c1f153f4b695a1350d6f76193
```

This checks both scorers on the public [pilot](pilot.json.gz) and [continuation](rest.json.gz) and recounts the matrices. It does not resimulate private actions. See the [registration and results](../2027-01-02-codex-475-atlas-relational-carry.md).
