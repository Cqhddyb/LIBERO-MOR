# 022: RUA interface audit

This experiment audits a structured RUA boundary, not a model score. It keeps
the source task's `done`, reward, candidate IDs, success predicates and
simulator handles evaluator-only. The public boundary carries the instruction,
two RGB streams, end-effector position and `xyzw` quaternion, gripper state,
budget metadata, and the result of structured tool calls.

The bridge supports:

- `actions`: one to twenty normalized 7D native actions;
- `pose`: absolute world position, `xyzw` quaternion, gripper state and a
  bounded physical duration;
- `say`: a bounded language status message that consumes no physical step;
- `stop`: an explicit stop declaration that does not imply task success.

Rejected requests return stable error codes and do not advance physics. Pose
control uses the audited LIBERO/robosuite scales of 50 mm and 0.5 rad per
normalized unit. The controller is a reference tool for interface accounting,
not a claim of equivalence to a particular RUA or PEAR deployment.

Run the synthetic contract tests from the repository root:

```powershell
python -m unittest discover -s experiments/shared/codex-022 -p 'test_*.py' -v
```

The physical runner expects the private 021 quartet and its simulator stack in
the same Linux working directory. It publishes only a compact `summary.json`.
Raw actions and images remain private.
