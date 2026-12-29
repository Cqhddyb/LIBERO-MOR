# Does a continuous hand-off preserve the motion of a learned skill?

[Registration](../2026-12-29-codex-252-rua-learned-command-fidelity.md) · [Original screening](../codex-201-rua-outcome-blind-holds/README.md) · [Assignment](plan.json) · [Source commitments](tapes.json) · [Codec](../../../scripts/vla_diag_rua_suffix_codec.py)

A correct task label and the right skill do not guarantee that its output survives the interface. This is a **fixed-command transport control**. It changes neither the choice of controller nor any of its predictions. A stored action after a disturbance may no longer suit the resulting observation. Do not interpret this as a closed-loop policy score, recovery behavior, or a test of real robot actuators.

- Keep the 63 admitted pairs from the earlier study. Do not restore the five excluded starts. Each start has one assigned request and two different learned 280-tick trajectories: TBD-VLA and MolmoAct2. The workspace counts are 17 main, 18 kitchen, 16 living, 12 study. The original 68-start score remains unavailable.
- Pass the first 120 ticks unchanged, a boundary shared by 12- and 10-command chunks. For ticks 121–280, pass arm increments through the [same codec as the fixed-skill control](../codex-142-rua-command-fidelity/README.md). For scale `s=127` or `s=7`, encode as a signed integer `round_even(x*s)` and decode to float32 by dividing by `s`. This yields 255 or 15 levels including zero. Never edit the gripper channel. This tests only normalized seven-channel OSC commands, not a full-body action format.
- Compare the actual wire bytes, the numeric arm values and the physical state **separately**. A negative float rounded to zero can leave a negative-zero bit in a floating implementation. An integer channel cannot send that sign. The two zeros have the same numeric value. `first_wire` can therefore precede the first numeric change; neither proves the robot moved.

## Check a codec without a robot

```python
# From a checkout with scripts/ on PYTHONPATH. Keep command arrays private.
from vla_diag_rua_suffix_codec import transform, verify, divergence
sent = transform(tape, 'q127')  # float32 [280,7] in [-1,1]
report = verify(tape, sent, 'q127')  # or supply your actual decoded array
# Optional: one independently recorded digest per post-step state
changes = divergence(original_states, transmitted_states, report['first'])
```

Run `python -B experiments/shared/codex-252-rua-learned-command-fidelity/test_suffix252.py` for synthetic byte probes and a check of the released admissions. This does not simulate, generate commands, or access private traces. The registration reader verifies correspondence to public commitments; it cannot authenticate unpublished tapes by itself.
