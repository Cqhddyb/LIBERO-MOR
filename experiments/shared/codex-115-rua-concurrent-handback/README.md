# Four concurrent runtimes, early returns and atomic rejection

`python scripts/vla_diag_rua_audit.py` recounts the [ledger](replays.jsonl.gz)
and [report](card.json), including the [112 host](../../../scripts/vla_diag_rua_hybrid.py).
There are **no new model calls or policy scores**. This is a runtime challenge
using 32 distinct fixed-action tapes from the other four starts of [100](../codex-100-rua-atlas-8b-live/README.md).
It does not repeat the eight parents in [112](../codex-112-rua-hybrid-parity/README.md).

- Launch four independent, software-rendered MuJoCo processes per batch.
  Keep each first grant active at tick 140. A shared barrier must issue four
  distinct tickets and the monotonic wait intervals must overlap. Check all
  four receipts before allowing the next wave. **8/8 waves** passed.
- At tick 120 the host gives a 60-tick grant. After 20 ticks a conflicting
  write from the direct controller must fail. Inject one of cancellation,
  interruption, worker-reported failure, or timeout at this block boundary.
  Each was exercised eight times. Check revoked tokens before resuming.
- At tick 240 grant 30 ticks; after 20, another 20-tick request exceeds the
  remaining grant even though the episode would allow it. Reject the whole
  block, return control and let the direct writer execute exactly 20 ticks.
  Both paths together gave **64/64 hand-backs and 64 observed resumptions**.
  All 128 invalid writes were rejected without advancing the simulator.
- Mask alternating camera channels by process at tick 140 and refresh both
  at 240. Mutate every delivered copy. Original view hashes, expected public
  views, all 8,960 requested and applied commands, full state-stream hashes,
  process metrics and terminals matched. The original physical gripper
  intervention is distinct from a loss of control authority.

For a private remeasurement use `stress115.py <other-starts-source> <new-root>
--stop 4`, then the same command with `--stop 32` only after checking the pilot.
Use the original CPU software EGL environment and validated `requested.npy`
tapes indexed by parent. Publish new measurements under a new registration.

Timeout is a **controlled status injection**, not a naturally observed outage.
The test establishes overlapping grants in separate processes, not a failure
rate, long-duration reliability, simultaneous same-process threads or safe
preemption *inside* a simulator callback. An uncertain backend is not resumed.
