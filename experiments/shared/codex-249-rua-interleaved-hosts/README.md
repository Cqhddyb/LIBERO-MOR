# Check session boundaries before starting several Hybrid robots

[Registration](../2026-12-29-codex-249-rua-interleaved-hosts.md) · [Host check](../../../scripts/vla_diag_rua_interleaved.py) · [Reference outputs](reference.json) · [Negative controls](test_interleaved.py)

**Two policies may be allowed to see exactly the same camera profile and still be looking at different worlds.** A cache keyed by camera, role and tick can mix their inputs. Adding a slot number is insufficient if that slot later starts a new episode. Keep the service local to one episode or give a shared backend a fresh, host-owned session identity on each reset. Do not use a policy-provided token as the owner or episode identifier.

From the repository root, Python 3.10+ with NumPy:

```sh
python -B scripts/vla_diag_rua_interleaved.py
python -B -m unittest discover -s experiments/shared/codex-249-rua-interleaved-hosts
```

For trusted adapters with the same API:

```python
from scripts.vla_diag_rua_interleaved import check_interleaved
from scripts.vla_diag_rua_hybrid import Hybrid
from scripts.vla_diag_rua_role_frames import RoleFrames

# Replace either factory, keeping a new host and frame service per episode.
report = check_interleaved(RoleFrames, 'fanout', host_factory=Hybrid)
print(report['totals'])
```

Declare `separate` for one capture per permitted role and camera, `fanout` when two publications use one identical raw capture. Use the [role check](../codex-248-rua-camera-conformance/README.md) for the full camera factory contract. The host factory must support `Hybrid` construction, `submit`, `read`, `delegate`, `release` and the public event and budget fields. No policy should have access to the host, the callbacks or the lease objects.

The test alternates calls on three **simultaneously live objects** in a deterministic order on a single thread. While B and C hold their grants at tick 10, A finishes and a new session takes its logical slot. The new and old slots use the same instruction and camera names; the generated image content and commands differ. The checks include the final observation after hand-back. This is not a throughput, race, simulator or long-duration stability test. See [physical multi-process dispatch](../codex-230-rua-independent-dispatch/README.md) separately.

| Per service, four synthetic sessions | Separate | Shared capture |
|---|---:|---:|
| Correct reads / requests | 160/160 | 160/160 |
| Captures / published variants | 80 / 80 | 40 / 80 |
| Exact seven-channel commands | 92/92 | 92/92 |
| Grants returned at tick 21 | 4/4 | 4/4 |
| Invalid operations refused without side effects | 42/42 | 42/42 |

The refusals include 20 wrong-time reads, 12 cross-session operations while both grants are active, two uses of the first A grant on its replacement and eight uses after expiry. The two services have identical per-session action and image digests. Six deliberately broken adapters are rejected: sharing between active sessions, reusing an earlier generation, rebinding a command, rebinding a return, changing the gripper zero sign and capturing before refusing a bad read. These are integration controls, not observations of real-world leaks or model failures.

## Offline host kit

Build from a checkout with NumPy. The output path must not exist. Two independent builds produced 29 members, 292,625 bytes, SHA-256 `26468fd392b0c5b733f4e86e035c3a8e98504e449196357f141b066909e3b83e`.

```sh
python -B experiments/shared/codex-249-rua-interleaved-hosts/bundle249.py --out RUA-Host-249.zip
# In a new directory, after extracting:
python -B -I -S check_host.py
python -B -I check_host.py --synthetic
```

[Report fields and adapter instructions](portable.md). `--measurements` checks your measured, disconnected writer packets. An omitted measurement is null, not a pass. Reference camera controls, hypothetical role mismatches and synthetic cases are kept separate. No model or physical controller is run by this kit.
