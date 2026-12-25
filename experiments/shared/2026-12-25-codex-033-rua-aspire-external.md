# Codex 033 / AT11: RoboRSIBench ASPIRE external-policy adapter

## 2026-12-25 | preregistration

### Question

Can the RoboRSIBench ASPIRE policy package be used as a real RUA input to
VLA-Diag, while preserving VLA-Diag's host-owned physical verifier, strict
terminal rules, pace accounting, and independent replay boundary?

### Decision

Yes, with an explicit two-layer adapter. ASPIRE's mature policy lifecycle is
reused at the policy boundary; its BEHAVIOR-1K tasks, runtime, scores and
simulator assumptions are not imported into the VLA-Diag denominator.

The adapter accepts an external policy tree containing:

- `policy.py` exporting `Policy(BasePolicy)`;
- the pinned `upstream/` checkout, `aspire_runtime/`, role prompts and
  `ports.json`;
- the documented upstream commit
  `fa00f0ef2bc1d91d594b9aa502c22133c9f538f7`;
- host-declared `policy_available_keys`, manually started external services,
  and a disjoint model/service usage ledger.

### Host mapping

| ASPIRE boundary | VLA-Diag RUA boundary |
| --- | --- |
| `BasePolicy.interact()` | One host-controlled RUA session per seed |
| `api.read(keys, ref=...)` | Atomic read from an authorized VLA-Diag frame snapshot; no hidden labels or simulator handles |
| `api.action(...)` / planning | Bounded LIBERO host action or trajectory request with actual executed-step receipt and observation reference |
| `done()` / `give_up()` / `reset()` / `submit()` | Playground retry and Exam single-attempt lifecycle, with independent Check determining strict success |
| `api.model.open/coding/call` | Host-metered model calls; logical requests and retry attempts remain separate |
| `api.model.request().attempt()` | Manual external-service ledger for SAM3/Contact-GraspNet-like services |
| `policy_available_keys` | Per-run observation allowlist; batch permission failures are fail-closed |
| manually started services | Evaluator records service identity and port/health evidence but never starts or mutates third-party services |

The action bridge is deliberately not a code-execution sandbox inside the
benchmark process. The external policy is run in its own worker/runtime boundary;
the VLA-Diag host owns observation delivery, action admission, step budgets,
reset, independent replay and scoring.

### Staged acceptance

1. **AT11-A, no-score package gate**: validate tree layout, upstream revision,
   ports, source digests, policy entrypoint, requested/available observation
   keys, service-start policy, model usage schema and Playground/Exam rules.
2. **AT11-B, external IPC gate**: run one real worker handshake and one
   read/action/declaration exchange. This produces no model score or physical
   denominator row.
3. **AT11-C, trusted-host physical pilot**: only after A/B pass, run a small
   matched Playground -> frozen-skill -> Exam pilot on non-sealed LIBERO inputs.
   Archive raw receipts, independent replay, strict/strict20, tolerant progress,
   recoverability, wall-clock/Pace and service/model ledgers.
4. **AT11-D, RUA diagnostic battery**: expand only if the pilot proves that the
   upper policy makes a non-forwarding decision or shows a measurable response
   to a registered intervention. Results stay in the RUA table and never enter
   the native VLA leaderboard.

### 2026-12-26 amendment: AT11-B1 worker availability gate

The official RoboRSIBench policy tree is still unavailable locally. To keep the
RUA path moving without changing that evidence boundary, AT11-B1 will run the
already pinned Qwen3-VL-2B worker through the existing external JSONL IPC gate on
an allowed idle GPU. This is only a real model/worker availability and
determinism gate for the lower-level RUA bridge. It is **not** an official
ASPIRE policy run, does not pass AT11-C, and produces no physical or model score.

The source checkpoint remains pinned to revision
`89644892e4d85e24eaac8bacfd4f463576704203` and the exact
`model.safetensors` byte size/hash already recorded by AT09aa. The worker sees
only the existing synthetic IPC packets; no simulator, scorer, hidden labels or
sealed tasks are exposed. The AT11-C physical pilot remains blocked until a real
ASPIRE policy tree and its manually started service-health receipts are present.

### Planned outputs

- `experiments/shared/codex-033-rua-aspire/aspire_external.py`
- `experiments/shared/codex-033-rua-aspire/test_aspire_external.py`
- `experiments/shared/codex-033-rua-aspire/README.md`
- a path-independent ASPIRE adapter manifest and no-score gate receipt;
- if and only if the physical gates pass, a separate RUA diagnostic card.

### Evidence boundary and exclusions

- `libero_object` tasks 7--9 remain sealed and untouched.
- No ASPIRE package, service, synthetic executor or positive-control witness is
  a learned-policy score.
- No claim will distinguish training coverage from architectural limitation from
  behavior alone; that requires a preregistered factor/control comparison.
- No new GPU or external service is started before the package gate is committed
  and pushed.
- The currently blocked external Qwen worker remains a no-go; this registration
  does not turn its zero-call receipt into a result.
- Forbidden/occupied nodes are not accessed, polled or stopped.

### Completion rule

AT11 is complete only when the package gate, IPC gate and any claimed physical
pilot each have independent verification artifacts. A package-only pass is
reported as compatibility, not as RUA capability.

## 2026-12-25 | AT11-B1 execution audit and no-go boundary

- The ASPIRE package gate remains valid: `7/7` adapter tests and the existing
  AT09 ASPIRE contract suite pass. No official RoboRSIBench policy tree or
  third-party ASPIRE service was available, so AT11-C was not started.
- The pinned Qwen snapshot was independently copied and verified on the retry
  nodes with size `4,255,140,312` bytes and SHA-256
  `7de1838c87a5349b016c26a1c3f7d2bc400a3d485f95ef39a7059ffd734977a0`.
- Commit `9378ce1` fixes a real gate portability defect: resolving a venv
  symlink changed `/data/junhanenv/venv/bin/python` into `/usr/bin/python3.10`
  and dropped the runtime site-packages. The gate now validates the executable
  without resolving the symlink; regression coverage is `5/5`.
- `4090-7` and `4090-48-5` were not used once their selected GPUs became busy;
  the worker's own lock and `nvidia-smi` checks rejected those launches. The
  retry on `Pro6000D-2` was rejected by the CUDA PCI identity gate: GPU 3 had a
  different CUDA ordinal/PCI mapping, while GPU 7 returned `cuInit` no device.
  `4090-9` received the verified snapshot, but its selected GPU was occupied by
  a new process group before launch.
- Therefore AT11-B1 has **no formal pass receipt**, `physical_trials = 0`, and
  `model_scores = 0`. Direct worker startup diagnostics and warmups are not
  benchmark calls and are excluded from all reported counts. This no-go status
  does not authorize AT11-C or any physical RUA claim.

## 2026-12-25 | official surface audit and adapter completion

The RoboRSIBench ASPIRE documentation was checked against the adapter's
normalized receipt protocol. The reusable boundary is now explicit and
audited: `Policy(BasePolicy)`, atomic `api.policy_available_keys` reads,
`plan_ee`/`plan_motion`, `navigation.map`, `robot.get_state`, bounded
`action`/`robot.move_joints` receipts, `policy.record`, `request.status`, the
Playground/Exam declaration lifecycle, and separated gateway/policy usage
ledgers. Declaration parameters (`seed_mode`, `generation`, `reason`, and
`declaration_source`) are retained rather than discarded; an adapter-sourced
fallback declaration cannot be counted as autonomous success.

The following tests pass after the audit:

- `codex-033-rua-aspire`: `9/9`;
- existing `codex-031-atlas` ASPIRE surface + compatibility suites: `12/12`;
- module self-test: passed with `physical_trials = 0` and `model_scores = 0`.

This remains a compatibility milestone only. The official policy tree, its
manually started SAM3/Contact-GraspNet service-health receipts, a real worker
IPC pass, and a trusted-host Playground -> frozen-skill -> Exam physical pilot
are still required before AT11-C. No ASPIRE task, service, or synthetic trace
is admitted to a native VLA denominator or reported as RUA capability.
