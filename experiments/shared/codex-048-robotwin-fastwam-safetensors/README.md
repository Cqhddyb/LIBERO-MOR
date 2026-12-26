# Codex 048 · FastWAM safetensors compatibility

This is a deterministic compatibility gate for the RoboTwin FastWAM pilot. It
maps the released HuggingFace/LeRobot checkpoint prefixes into the pinned
XPolicyLab FastWAM model namespaces without changing checkpoint bytes.

```powershell
python -m unittest discover -s experiments/shared/codex-048-robotwin-fastwam-safetensors -p "test_*.py" -v
```

The shim is only injected into the isolated pilot process. It is not a claim
that the checkpoint is a native VLA checkpoint or a VLA-Diag score.
