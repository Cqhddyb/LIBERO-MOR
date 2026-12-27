# A single 560-tick episode across a RUA hand-back

[Protocol and evidence limit](../2026-12-28-codex-157-rua-long-handoff.md) · [Trusted host](../../../scripts/vla_diag_rua_fixture.py) · [Checks](test_fixture157.py)

**Synthetic transport tests only.** The [registered physical panel](../codex-156-atlas-actuated-quartets/README.md) did not complete. None of its tapes, including the verified subset, were used in this check. No new camera observations, simulations, policy outputs or success rates.

## Verify your interface

```sh
python scripts/vla_diag_rua_fixture.py --self-check
# Optional: an uncompressed NumPy array of your own normalized OSC commands
python scripts/vla_diag_rua_fixture.py --tape /path/to/own-commands.npy
python -m unittest discover -s experiments/shared/codex-157-rua-long-handoff
```

Use a finite, native float32 `560 × 7` array in `[-1,1]` (translation, rotation, gripper). The program has no simulator. It compares every received byte, including signed zeros, with the source. It uses dummy sensors and one unit of **logical** time per acknowledged tick. It does not measure wall time or interpret a motion. The command payload is not printed.

| Writer, first → second half | Blocks | Delegated blocks returned | Returned with physical ticks left | Final grant at budget end |
|---|---:|---:|---:|---:|
| Direct → Direct | 28 | 0 | 0 | 0 |
| Direct → Skill | 28 | 14 | 13 | 1 |
| Skill → Direct | 28 | 14 | 14 | 0 |
| Skill → Skill | 28 | 28 | 27 | 1 |

Each path uses the same synthetic tape in 20-tick blocks. The host rejects each deliberately repeated ticket without a second call to the backend. Two same-tick reads at 0 and at 280 use one capture per tick, followed by a final capture at 560. Mutating the delivered copy cannot change the cached image. No declaration was supplied: `not_received` is neither a success nor a failure declaration. A physical return with ticks left is **not** authorization to act after a deadline.

## Integrate on the trusted side

```python
from scripts.vla_diag_rua_fixture import FixtureDeclarationWindow

# Construct once, before the first sensor request. The evaluator owns all callbacks.
host = FixtureDeclarationWindow(instruction, initial, step, budget=560,
    wall_ns=wall_budget_ns, frames=frames, cameras=('front', 'wrist'), profile='public')
# Before waiting for a writer, reserve 1–20 ticks with one opaque host ticket.
ticket = host.issue('skill', 20, frame=host.tick)
receipt = host.submit(ticket, normalized_block)  # exactly 20 lists of seven numbers
# If a response was lost, read host.status(ticket). Never resend its actions.
```

Use the same `host` for direct blocks (`'direct'`), changes of owner and terminal observation. Use `abandon(ticket)` if the writer never answered. Check `availability()` before offering another request. A callback exception can mean **unknown execution** even if earlier ticks were acknowledged. Never retry. After all ticks are confirmed, use `begin_declaration` and `finish_declaration` as in the [declaration protocol](../codex-149-rua-declaration-clock/README.md). Both still consume the original wall deadline. Keep all tickets and callbacks inside the evaluator. A reported `DONE` must not replace an independent judge.

For a control-only test, `FixtureCommandWindow` omits reporting, while the lower-level `FixtureHybrid` exposes explicit bounded leases without a wall deadline. The middle tick is **not** a reset or an automatic owner change. A lease already in force may span it. These opt-in hosts are for one fixed horizon and continuous actions only. They do not change the legacy pose protocol, authorize privileged tools, or create a second budget on 280-tick tasks.
