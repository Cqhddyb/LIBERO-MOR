# Let the supervisor choose both actions / 两次交还都由参测者决策

[Registration](../2026-12-30-codex-316-rua-composed-live.md) · [Serial bridge](../../../scripts/vla_diag_rua_composed_live.py) · [Fresh-camera host](../codex-305-rua-live-camera/README.md) · [Offline contrast](../codex-315-rua-composed-router/README.md) · [Tests](test_live316.py)

**This is an interface, not another result.** At the first hand-back the supervisor can answer two smaller questions instead of giving one direct order. At the next hand-back the **same participant** must independently choose B's destination using a new observation, even if the correct answer seems obvious. The offline comparison previously supplied that destination. It is forbidden to supply it here.

```sh
D=experiments/shared/codex-316-rua-composed-live
python -B -I -S "$D/selftest316.py"
python -B -I -S -m unittest discover -s "$D"
```

The [synthetic peer](selftest316.py) gives the **wrong** second answer on purpose. Expect `commands: ["true", "false"]`, two outer questions, three inner calls and `score: null`. If the host corrected the answer on the participant's behalf, the test would fail. No simulation or model is involved.

| Host boundary | Inner calls under `composed` | Authority and accounting |
|---|---|---|
| Tick 280 | Current bin without a goal; requested bin without the prior answer. Both calls receive the same ordered front/wrist pair. | Compare decoded answers. A mismatch requests retry. One invalid answer prevents the next grant. Both calls still count. |
| Tick 560 if reached | Original `second_to_basket` question, forwarded unmodified with the **new** pair. | True selects basket, false selects tray, invalid stops. The peer can disagree with the user. |
| Tick 840 if reached | None | The host verifies returned grants and scores physical outcomes, not the agent's declaration. |

`retry` and `mismatch` use the [corresponding single question](../../../scripts/vla_diag_rua_return_probes.py) instead at tick 280. Choose one rule and one answer mapping (`direct` or `reverse`) **before** freezing each submission. `reverse` changes only the first-return readouts, not the second routing question. Never pick the best setting per trial. The two-question rule has extra work; this is not a constant-compute ablation.

## Integrate a trusted stateless peer

Follow the [host qualification and participant instructions](../codex-301-rua-live-entry/README.md) using **`scripts/vla_diag_rua_fresh.py`** as the host. The private peer must accept canonical JSONL with only `text` and `rgb` (front, wrist, each RGB8 256×256), and return the same question digest convention and one of the strings `true`, `false`, `INVALID`. Support `selection` and `second_to_basket`. The first two inner calls are independent: no conversation, reading evaluator files, passing an earlier answer, lookup by known images or resetting a camera. Reuse neither pixels across hand-backs nor memoized answers across sessions. A subprocess is not a security sandbox.

For a qualified software-rendering host, set `PEER` to an absolute, resolved executable and `PARTICIPANT` to the digest of the frozen model, revision, preprocessing, decoder, runtime and hardware manifest. Keep these private. Pin the rule, label assignment, bridge sources and executable bytes **in addition**:

```sh
BRIDGE=scripts/vla_diag_rua_composed_live.py
IDENTITY=$(python -B -I -S "$BRIDGE" identity --rule composed --code direct \
  --participant "$PARTICIPANT" --peer "$PEER")
```

Supply a private executable wrapper as `--worker` to the host. Its invocation should be equivalent to the following with absolute paths, frozen values and a new evaluator-controlled `LOG` for the panel. Do not write diagnostics to stdout.

```sh
exec python -B -I -S "$BRIDGE" serve --rule composed --code direct \
  --participant "$PARTICIPANT" --peer "$PEER" --identity "$IDENTITY" --log "$LOG"
```

Use that identity and the wrapper with the original host `freeze`, then `run` once. Keep the frozen `PLAN`. Qualify the 16-position development panel before any 584-position transfer; never mix them. The host starts only **one** serial supervisor. The 120 s outer deadline is unchanged; each inner exchange has a 50 s safeguard. A malformed exchange, missing return, duplicate outer request or timeout is not an `INVALID` answer and must not be resent. The same frame may legitimately be seen under opposite instructions. A new capture can have identical pixel values to a previous one: use the host's capture evidence, not just byte inequality.

At completion independently preserve `LOG_SHA256`, the SHA-256 of the raw route log, along with the plan commitment. Do not take both the log and the trusted digest from an unverified submission. Run:

```sh
python -B -I -S "$BRIDGE" audit --ledger "$OUT/ledger.json" --plan "$PLAN" \
  --log "$LOG" --log-sha256 "$LOG_SHA256"
python -B -I -S scripts/vla_diag_rua_live_report.py --ledger "$OUT/ledger.json" \
  --plan "$PLAN" --out my-report
```

The audit first checks the original host plan, physical commitments and all replayed positions. It then ties the ordered subquestions to each actual decision, including the supervisor's second route and both timing levels. `peer_exchange_within_wait_ns` is **inside** `host_wait_ns`, not an extra charge or pure model compute. Subquestions do not add physical observations or control ticks. The log contains digests and answers, not images. Independent observers can check consistency but cannot recover pixels or authenticate unobserved model internals. Keep the original restricted evidence, including the evaluator's receipt and service configuration.

**中文验收：** 先跑合成例子，确认即使第二步答错也原样执行选择，不由宿主替答。正式比较要固定宿主、相机、技能、预算、模型和编码，单列子调用数。先核验真实交还、同一时刻双图、每个实发动作和独立回放，再读必切换对与严格、低影响、带运输见证结果。示例和离线分支均不能记为线上成绩。
