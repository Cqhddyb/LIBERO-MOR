# Codex 044: live host core

This directory contains the host-owned execution seam for a real
RoboRSIBench-ASPIRE `Policy(BasePolicy)` worker. It is deliberately separated
from the third-party runtime: the host owns observation permissions, action
admission, lifecycle boundaries, timing, request receipts, and the independent
VLA-Diag score boundary.

## Current implementation

`roborsi_live_host.py` provides a deterministic in-process worker seam. It is
used to validate the exact normalized events that a future socket server will
persist, while keeping `physical_trials = 0` and `model_scores = 0`.

It does not:

- import or execute the third-party RoboRSIBench runtime;
- start SAM3 or Contact-GraspNet;
- claim the official RoboRSIBench score;
- access `libero_object` tasks 7--9.

## Contract test

```powershell
python -m unittest discover -s experiments/shared/codex-044-rua-roborsibench-live-host -p "test_*.py" -v
python experiments/shared/codex-044-rua-roborsibench-live-host/roborsi_live_host.py
```

A physical result still requires a real worker IPC receipt, manual service
health, VLA-Diag independent Check, strict/strict20/relaxed/weak scoring and
CPU/no-render replay.
