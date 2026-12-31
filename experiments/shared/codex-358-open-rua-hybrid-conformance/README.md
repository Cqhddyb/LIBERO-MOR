# Codex 358 · Open-RUA Hybrid execution conformance

This is the **execution-facing** RUA layer requested after reviewing the
HomeParty Open-RUA Hybrid report and the public RoboRSIBench/ASPIRE interface.
It is a score-free host contract, not a model result and not a private
HomeParty implementation.

## What it fixes

The earlier RUA modules checked individual pieces, but an external adapter could
still pass a fixture while hiding the most important end-to-end failure modes:

- an action being silently reduced to a skill ID instead of a continuous
  full-body vector;
- the brain and cerebellum reading different camera frames, or a zero-read
  stale cache being reported as a fresh observation;
- camera acquisition, delegation and dispatch time being omitted from the real
  control clock;
- a delegation never returning control even though the cell declared a required
  hand-back;
- a Playground-only `revise`/`repeat` operation appearing in an Exam; and
- an `unknown_execution` continuing into more actions or being retried as if it
  were a model failure.

`open_rua_hybrid_conformance.py` makes these requirements executable for a
third-party `policy.py` / `Policy(BasePolicy)` adapter before a physical run.
It accepts a canonical JSON trace (also usable as JSONL records after host-side
assembly) and emits only a conformance summary plus a score-free receipt.

## Contract

### Lifecycle

- Playground permits `append`, `revise`, `repeat`, `done`, and `give_up`.
- Exam permits only `append`, `done`, and `give_up`.
- `revise`/`repeat` must declare `same_seed=true`.
- Every operation has monotone remaining wall budget; no reset replenishes it.

This mirrors the public ASPIRE lifecycle boundary while keeping the benchmark
clock and scoring boundary under the host.

### Per-tick evidence

Every tick must contain:

1. one fresh physical camera read and an immutable packet shared by `brain` and
   `cerebellum`; cache hits are counted but cannot substitute for the fresh
   read;
2. a continuous bounded vector over the declared full-body channels;
3. a `direct` brain-owned action, or a `delegated` cerebellum-owned action with
   an explicit `brain_to_cerebellum` token;
4. an explicit `cerebellum_to_brain` return before a successful `done` when the
   handoff declared `expected_return=true`;
5. acquisition + brain + cerebellum + dispatch timing whose sum is no greater
   than `control_ms`; and
6. an execution status. `unknown_execution` and `rejected` are terminal.

The task binding rejects `libero_object` task IDs 7--9 before any tick is
accepted. Compatibility mismatches use `NC` with no numeric zero.

### Direct/Hybrid fairness

`compare_direct_hybrid()` requires a matched task, seed, initial state, action
and observation schemas, camera policy, runtime/policy/service revisions, rate,
tick budget and wall budget. The only intended cell factor is control path
(`direct` versus `hybrid`).

## Verification

```powershell
python -m unittest discover -s experiments/shared/codex-358-open-rua-hybrid-conformance -p "test_*.py" -v
python experiments/shared/codex-358-open-rua-hybrid-conformance/open_rua_hybrid_conformance.py path/to/trace.json
```

The module never starts a model, simulator, service or GPU job. A conforming
trace is still **not** a benchmark score: the existing independent physical
checker, strict/strict20 replay and CPU/no-render replay gates remain mandatory.

### Admission correction (360)

`compare_direct_hybrid` takes **only** the cell metadata fields listed in that function plus `control_path`, not a full trace. It now rejects missing, blank, null, mistyped, unknown and unequal bindings, including two identical omissions. The comparison is a necessary metadata check, not authority to run. The organizer must separately freeze phase, attempts, model and skill identities, reset conditions, actual visibility, units, controller and checker.

For the shared-packet baseline, one physical read plus cache hits equals the number of requests exactly. Supply a frame ID per request, identical inside a tick and fresh across ticks, and one common snapshot and source stamp for both roles. Equal **pixel content** at different times is permitted; reusing the **identity** is not. Packet keys must match the declared baseline. Grant tokens are single use. Unknown or rejected final dispatches and their lifecycle terminals must agree in both directions. An unresolved delegated dispatch records any outstanding expected return; it cannot be counted as a return, a task outcome or permission to retry.

`sum(control_ms)` must fit the sum of explicit lifecycle debits (`before − after`), not elapsed gaps. The clock is for disjoint intervals, not for summing overlapping execution. This checks aggregate accounting, not event-by-event clock authenticity. See [the real Worker qualification](../codex-359-rua-aspire-wire/README.md) for a different, snapshot-based protocol. Do not relabel its logical steps as shared-camera physical ticks.
