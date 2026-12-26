# Codex 051 · ASPIRE-shaped Worker adapter for VLA-Diag RUA (revision c051001)

## Verdict

**Yes, RoboRSIBench ASPIRE is reusable for our RUA evaluation, but only as a
mature Worker/Policy lifecycle and evidence front-end.**  It is not allowed to
become VLA-Diag's physical scorer or denominator.

The official ASPIRE page gives us a useful stable boundary. Revision c051001 additionally matches the public Response/request/policy/model helper names: an external
`Policy(BasePolicy)` implements `handshake()` and `interact()`, reads only
`api.policy_available_keys`, uses `Response.result`, sends bounded robot/action
requests, and separates Playground from frozen Exam.  Codex 051 mirrors that
public API shape on top of the existing VLA-Diag `LiveHost`.

## Reuse mapping

| ASPIRE surface | VLA-Diag ownership after adaptation |
|---|---|
| `Policy(BasePolicy)` / `handshake` / `interact` | external RUA policy entrypoint and lifecycle |
| `api.read` + `policy_available_keys` | host-authorized observation snapshot; atomic permission denial |
| `api.robot.plan_ee` / `plan_motion` | host planner receipt; planner must be externally bound |
| `api.robot.get_state` / `navigation.map` | host-authorized snapshot; no hidden simulator state |
| `api.action` / `request.status` | bounded action admission, physical execution receipt and timing |
| `api.done` / `api.give_up` | agent declaration only; independent VLA-Diag Check decides success |
| `reset` / `submit` / `finish` | Playground-only lifecycle; Exam rejects reset/finish |
| `api.model.*` | disjoint `gateway` / `policy` usage ledger; no double billing |
| ASPIRE `plan.json`, frozen skills and service receipts | provenance evidence, never a score by themselves |

The adapter is intentionally **not** a fake implementation of the private
RoboRSIBench socket protocol.  It is the host-owned seam that can be connected
to a trusted RoboRSIBench `run_policy(..., connection=...)` worker once the
real policy checkout is available.  This avoids inventing a wire protocol and
keeps the first physical run auditable.

## What this experiment proves

- A synthetic `Policy(BasePolicy)`-shaped worker can use the documented
  response/API semantics against the VLA-Diag host.
- Read permissions are atomic: a batch containing one unauthorized key
  delivers no observation and is recorded as a denial.
- Action steps are charged by actual executed steps and remain bounded by the
  host budget.
- `done` is not enough: `autonomous_success` additionally needs the independent
  host Check and an agent declaration.
- Adapter declarations (`declaration_source="adapter"`) are not autonomous.
- The score boundary remains `physical_trials=0`, `model_scores=0`, and
  `official_score_imported=false`.

This adds no physical RUA result and does not start SAM3,
Contact-GraspNet, RoboRSIBench, a simulator, or any GPU process.

## Tests

```powershell
python -m unittest discover `
  -s experiments/shared/codex-051-rua-aspire-worker-adapter `
  -p "test_*.py" -v
```

## Next physical gate

1. Locate a trusted RoboRSIBench checkout and pin its ASPIRE upstream to
   `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`.
2. Run the official Worker through a separate process using the host adapter;
   do not import third-party policy code into the scorer process.
3. Manually health-check SAM3 and Contact-GraspNet and save their receipts.
4. Run one non-sealed Playground, freeze the skill manifest, then one Exam
   seed.  Use only `libero_spatial/object/goal/libero_10` tasks outside the
   permanently sealed `libero_object` tasks 7–9.
5. Attach the independent VLA-Diag checker, strict/strict20/relaxed/weak,
   terminal hold, recovery and CPU/no-render replay before admitting a RUA
   result into a separate RUA table.
