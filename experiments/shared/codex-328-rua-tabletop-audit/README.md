# Four-table RUA: check the benchmark or grade a supervisor

[Registration](../2026-12-31-codex-328-rua-tabletop-audit.md) · [Offline CLI](../../../scripts/vla_diag_rua_tabletop_audit.py) · [Public control report](controls.json) · [Run a participant](../codex-322-rua-tabletop-participant/README.md)

**中文入口**：从仓库根目录跑下面一条命令，无需模型、仿真器或 GPU。`controls` 复查评测条件，不给模型打分。`participant` 只读取同一先导协议下独立封存的 16 个会话。两种模式不会把 640 个对照位置加到模型分母。旧版 584 位置使用[原入口](../codex-314-rua-live-report/README.md)。

## 1. Reproduce the controls (Python 3.10+, standard library)

```sh
python -B -I -S scripts/vla_diag_rua_tabletop_audit.py controls --verify experiments/shared/codex-328-rua-tabletop-audit/controls.json
```

The reader rebuilds the reports from public receipts and checks every parent digest. It does not rerun physics. Use `--json` to emit the complete summary. The canonical JSON SHA-256 (excluding the final newline) is `c518451c1c19e16e49a3735c9a04699d9ea4c43d343e3a1db2ec987024adfedc`.

| What to verify | Unit | What the records show |
|---|---|---|
| [Freshness](../codex-318-rua-tabletop-frames/README.md) | 328 first deliveries across both panels | 984 same-tick rereads matched. At one second earlier all labels matched but neither camera ever matched byte for byte. |
| [Physical choices](../codex-319-rua-tabletop-controls/README.md) | 4 pilot and 160 remaining resets, kept separate | Under the requested target for B, strict completion requires switching the first choice on 6/8 and 57/320 same-instruction pairs respectively. A requested target is not a guaranteed delivery. |
| [Motion interface](../codex-325-rua-block-fidelity/README.md) | 16 pilot positions, one object pair | With A's true location supplied to the fixed rule, reducing both motion blocks to 15 levels changes strict finishes from 14 to 10, and the number of required switches from 6 to 1. These are fixed command streams, not replanning. |
| [No-image rule](../codex-324-rua-text-baseline/README.md) | 640 remaining positions | 384 strict finishes vs 315 for waiting. Both starts succeed on 69/320 pairs but on 0/57 requiring a switch. With transport evidence, the rule finishes 310 vs 315 for waiting. |
| [Retry allocation](../codex-327-rua-intent-exchange/README.md) | Same 640 positions | Exchanging the triggering instruction at fixed volume (154 retries) gives 248 strict finishes: 9 gains and 145 losses. Neither policy sees images. |
| [Host stop test](../codex-326-rua-return-smoke/README.md) | Separate scripted run on the 16 pilot positions | 24/24 issued blocks returned on time. Another 24 never started. Zero complete paths; no model score. |

`q127` and `q7` denote 255 and 15 motion levels. The four entries are unchanged, A only, B only, then both. The remaining panel and the pilot have different objects and purposes. Do not pool them or rank participants against privileged controls.

## 2. Audit your own sealed pilot

Use the [participant host](../codex-322-rua-tabletop-participant/README.md) to register `PLAN` before starting, and save `SEAL` independently from its successful `SEALED` line. Never infer either digest from an untrusted submission. The offline reader accepts the original canonical JSON or `.gz` ledger. It does not start an executable.

```sh
CLI=scripts/vla_diag_rua_tabletop_audit.py
python -B -I -S "$CLI" participant --ledger "$OUT/ledger.json" --plan "$PLAN" --seal "$SEAL"
```

For the [dedicated 8B identity](../codex-320-rua-composed-peer/README.md), also pass **both** `--worker "$WORKER" --worker-seal "$WORKER_SEAL"` from the independently captured worker archive (`gate` and `calls`). Do not provide them for a generic enrollment. Generic identity is declared, not authenticated by this reader. Known host-test identities and executables are refused. A digest cannot prevent impersonation or prove model isolation.

- **Action and outcome:** read `host.first` to distinguish finding A, understanding the goal and two errors yielding the right action. `host.switches` reports opportunities along both axes, completions, and correct commands *with* completion. A zero opportunity count means not applicable.
- **Earliest loss:** `decisions.outcomes` separates no physical solution in the measured arms from an invalid reply or a choice closing the last option at either return. These partitions sum to 16 for each endpoint. [Hindsight limits](../codex-323-rua-decision-limits/README.md) are not participant scores.
- **Time:** `host.timing` separates wall, simulation, camera and other costs. A legitimate refusal ends at the actual boundary. `host.adapter` retains repeated exchanges and nested waits. Never add a child interval to its parent. Unknown model compute remains `null`. Worker service includes preprocessing and transfers; it is not pure GPU compute.

Append `--json` to save the two complete checked cards together; pass `--verify FILE` on a later run to check the saved report. Store private receipts separately. Do not compare the pilot with the old transfer panel or call a fixed-skill supervisor an unrestricted code agent.

```sh
python -B -I -S -m unittest discover -s experiments/shared/codex-328-rua-tabletop-audit
```
