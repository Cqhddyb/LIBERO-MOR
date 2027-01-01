# One native motor stream, three RUA command paths

[Registration](../2027-01-01-codex-455-rua-fixed-motor-parity.md) · [CLI](../../../scripts/vla_diag_rua_motor_parity.py) · [Lookup worker](replay455.py) · [RUA quickstart](../../../docs/vla_diag_rua_start.md)

**What is controlled?** An identical stream of normalized 7-D motor commands and synthetic sensor inputs. A real pair-worker subprocess receives top-first images, converts them to the native bottom-first convention, then recovers each response by its model-facing input bytes. It is a lookup, not an agent. The replay never opens a simulator, queries the original policy, or executes submitter code. One stream, not three sets of model evidence. This isolates host-side translation and arbitration **after** the native policy has replied. It cannot detect a bad answer already present in the native stream.

From the repo root (Python ≥3.10 with NumPy):

```sh
python -B -I scripts/vla_diag_rua_motor_parity.py --demo --width 8 --text
python -B -I scripts/vla_diag_rua_motor_parity.py --demo --width 12 --text
python -B -I experiments/shared/codex-455-rua-fixed-motor-parity/test455.py
```

| Artificial fixture | Native proposals → applied | Direct / skill ticks in alternation | Returns → direct / redelegate / end in alternation | RGB captures + hits (direct / delegate / alternate) |
|---|---:|---:|---:|---|
| [H=8](demo8.json) | 35 × 8 → 280 | 136 / 144 | 18 → 17 / 0 / 1 | 70+0 / 70+70 / 70+36 |
| [H=12](demo12.json) | 24 × 12 → 280 | 136 / 144 | 12 → 12 / 0 / 0 | 48+0 / 48+48 / 48+24 |

In the first example the fully delegated route returns **35** times, but has only **34** opportunities to continue and **zero** direct takeovers. The second example checks **all 12** proposals at tick 276 before delivering only four. Both examples reproduce the same independent 280-row fixture. These are byte deliveries, not 560 physics ticks or two tasks. Camera counts are not speedups.

## Supply an independently fixed motor ledger

1. Choose a lowercase SHA-256 identifying the entire policy configuration, not a filename. Make an input plan. It does **not** authorize any model requests.

```sh
python -B -I scripts/vla_diag_rua_motor_parity.py --plan --policy POLICY --width 8 --out plan.json --text
```

2. Preserve the returned `pin` externally. Each row contains `t`, `packet` (native wire SHA-256), and `typed` (length-prefixed instruction, bottom-first front and wrist RGB, little-endian float32 position/quaternion/finger positions). The raw inputs are generated locally: with `scripts/` on the host import path, call `vla_diag_rua_motor_parity.packet(t)` to get `(native_bytes, typed_hash)`. These are the native worker's `predict` header and two binary images. No scene, evaluator, timestamp, role, or expected action is sent. A separately authorized producer resets once and uses the ordered packets once, retaining each full reply before any cropping. Never rerun a consumed, interrupted or uncertain request to fill a gap.

3. Store a private JSON object with exactly `pin` and `blocks`. Each entry is `{"t": 0, "packet": "...", "chunk": [...]}` in plan order. `chunk` must be a complete H × 7 array, finite in [−1,1], serialized without losing float32 precision (`array.astype('float32').tolist()` after source validation). Do not round decimals, flip signs or re-bin the gripper. Seal the exact file bytes with SHA-256 and keep the seal separately. Raw commands are not for publication.

```sh
python -B -I scripts/vla_diag_rua_motor_parity.py --ledger private.json --policy POLICY --width 8 --pin PIN --seal SEAL --out report.json --text
```

The work directory is a new local temporary folder with only trusted repository code and a data-only lookup; use a private machine. The JSON report does not include the images, instruction packets or actions. A seal checks consistency, not provenance. `proposed` covers every native row, `applied` covers only the 280 rows acknowledged by the sink. Only the last block can be truncated. Every grant, successor, capture and cache hit is reconciled by the [mixed-width host](../codex-447-rua-unequal-horizons/README.md) and matched against a separately calculated schedule. All routes must also match the native stream, not just each other. Timings are checked for completeness but excluded from the deterministic report: lookup cost is not inference latency. `success` and `pace` are null by construction.
