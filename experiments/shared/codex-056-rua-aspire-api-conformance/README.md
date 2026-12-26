# Codex 056 · RoboRSIBench ASPIRE API conformance bridge

## Decision

Yes: the RoboRSIBench/ASPIRE interface is useful for our RUA evaluation, but it
must be used as the **external policy ingress and lifecycle**, not as the
VLA-Diag scorer or native-VLA denominator.

The official public surface gives us a mature, reusable contract:

- `Policy(BasePolicy)` with `handshake()` and `interact()`;
- `Response.id`, `Response.status`, `Response.result`, and attachments;
- atomic `api.policy_available_keys` reads;
- `api.action`, `api.request.status`, planning, and navigation namespaces;
- Playground/Exam separation and `done` / `give_up` / `submit` lifecycle;
- host-metered gateway calls and policy-owned external-service usage reports;
- `api.policy.record` for program/verification evidence.

Codex 051 already had the correct host-owned score boundary. This experiment
closes the API compatibility gaps found by comparing the current adapter to the
public ASPIRE docs: `Response.id`, `api.request.status`, `api.policy.record`,
`model.responses`, and the synchronous `api.model.request(...).attempt()`
helper are now available. The generic action form remains backward compatible,
while the documented `qpos`, `valid_mask`, `groups`, `steps`,
`decision_basis`, and `capture_ref` shape is accepted.

## What this does not claim

This is an API/conformance smoke test only. It does **not**:

- execute the private RoboRSIBench socket protocol;
- start SAM3, Contact-GraspNet, a simulator, or a GPU process;
- turn the official ASPIRE score into a VLA-Diag score;
- produce a physical RUA trial;
- touch sealed `libero_object` tasks 7--9.

The smoke receipt must therefore remain:

```text
physical_trials = 0
model_scores = 0
official_score_imported = false
```

## How this enters the real RUA run

The real path is now:

```text
RoboRSIBench Policy(BasePolicy)
  -> ASPIRE public API shape
  -> isolated Worker / host adapter
  -> VLA-Diag physical host
  -> independent Check + strict/strict20/relaxed/weak
  -> CPU/no-render replay
  -> separate RUA Diagnostic Card
```

`plan.json`, `model-usage.json`, frozen skill manifests, and ASPIRE run
reports are provenance/evidence. They never replace the independent VLA-Diag
checker.

## Test

```powershell
python experiments/shared/codex-056-rua-aspire-api-conformance/aspire_api_conformance.py --self-test
python -m unittest discover -s experiments/shared/codex-056-rua-aspire-api-conformance -p "test_*.py" -v
```

The next physical gate remains a trusted RoboRSIBench checkout plus a real
Worker IPC receipt and manual service-health receipts. This commit does not
pretend that those inputs exist locally.
