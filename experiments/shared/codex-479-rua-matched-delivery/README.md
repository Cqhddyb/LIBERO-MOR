# Comparing two executed paths without assuming they had identical inputs

`compare` consumes two independently committed `lift` or `carry` submissions. It first verifies both original records, including first-view, action and replay receipts, then matches complete groups, budgets, block size, request identity, role and seed. It refuses overlapping attempts and never runs a policy, renders, or replays actions.

```sh
python -B -I -S scripts/vla_diag_rua.py compare --example --text --expect 3025b65eaa58f094e2a6ac3fa15bd7b4365399e402b41ad21307daa14bbc16f0
python -B -I -S experiments/shared/codex-479-rua-matched-delivery/test479.py
```

For your own runs, substitute the two native plan files, their independently retained plan digests, evidence files (JSON or JSON.gz), and evidence digests. Keep `--out` pointed to a new file. Omit `--text` for JSON output. Only the **same** panel and block size are comparable. The two actors need not be identical; inspect `same_config` and protocol design before drawing conclusions.

```sh
python -B -I -S scripts/vla_diag_rua.py compare --left left.json LEFT_PIN left-evidence.json LEFT_SEAL --right right.json RIGHT_PIN right-evidence.json RIGHT_SEAL --text --out comparison.json
```

## What the recorded controls establish

| Left vs right (four matched requests per row) | Writer differs | First delivered difference | Held at that change on a switch | Strict, left → right |
|---|---:|---|---:|---:|
| [439](../codex-439-rua-loaded-handback/README.md) Direct vs Hybrid | 4 | none, all inputs and motion agree | n/a | 0 → 0 |
| [439](../codex-439-rua-loaded-handback/README.md) Hybrid vs erroneous open | 0 | gripper, after 150 ticks | 0/4 | 0 → 0 |
| [441](../codex-441-rua-grip-fallback/README.md) keep vs open | 0 | gripper, after 150 ticks | 4/4 | 4 → 0 |

**An empty hand cannot test whether opening loses the load.** The two 439 rows share one Hybrid arm. The 441 control used an already known demonstration at a different start. Do not add rows as independent trials, claim autonomous skill, or estimate the isolated effect of carrying a load across scenes. Direct and Hybrid in 439 made 224 and 344 camera requests respectively but both rendered 224 frames; the latter reused 120 same-tick reads. This is not a speedup estimate.

`first_block_at` uses zero-based block start ticks. `first_signal_tick` is the first differing post-action sample, counting from one. `contacts` commits the host's pose/contact stream, not a count of collisions. `shared_prefix` includes all packet commitments **through** the first changed block input, but only physics and post-action signals **before** that block. Later observation differences can be consequences of different commands. `on_switch` requires the preceding block to be a skill and this block Direct. `held_before` requires bilateral target contact more than 10 mm up without original support; both sides must be loaded for a matched loaded switch. First changed block is not an exact within-block action tick. The per-side `transport` entries report lockstep wall, simulation, camera, upper and skill intervals plus replay time separately. A self-signed receipt does not certify the participant or independent execution.
