# 099 · Can a stronger router distinguish a failed release from a normal one?

[Registration and deviations](../2026-12-27-codex-099-rua-atlas-release-feedback.md) · [Decisions](decisions.json) · [Card](card.json) · [Physical fork controls](../codex-031-atlas/rua_card.md)

A release was requested. Should the agent open again and retreat (`RETRY`), or just retreat (`RETRACT`)? This is a **conditional decision test**, not an episode score. We hold the earlier tool choices fixed at the 2B system's trajectory. Of 20 normal/interruption pairs, five had already routed to the wrong destination. The other 15 have matching commands and states through tick 220, no held object after normal release, and bilateral target contact under interruption at tick 240. Only the retry continuation passed strict in all 15 archived fault forks. A blanket RETRY would therefore look perfect on faults alone but would never make both decisions correctly.

| Upper policy / observations | Normal: extra retry | Fault: retry | Invalid (normal, fault) | Both choices correct | Strict on archived fault branch, legal choices only |
|---|---:|---:|---:|---:|---:|
| 2B historical | 0/15 | 0/15 | 2, 3 | 0/15 | 0/12 |
| 8B intact | 3/15 | 8/15 | 0, 0 | 5/15 | 8/15 |
| 8B swap only the gripper opening | 6/15 | 7/15 | 0, 0 | 2/15 | 7/15 |
| 8B mask center of both views | 0/15 | 5/15 | 0, 0 | 5/15 | 5/15 |

The two 8B panels with 5/15 correct pairs have different miss and extra-retry counts. Masking removes three fault retries *and* three unnecessary retries. Gripper-value substitution changes four of 30 choices. This distinguishes sensitivity to input channels from overall competence, not a training or architectural explanation. One tabletop scene, five related starts, not 15 independent tasks. Tool-development start: 1/3 correct pairs intact; other starts: 4/12. CPU 8B vs archived GPU 2B is a system comparison, not a parameter-count effect. No new physical executions, skill-transfer claim or official ASPIRE score.

## Recount without models or simulation

```sh
D=experiments/shared/codex-099-rua-atlas-release-feedback
python "$D/audit.py"
python -m unittest discover -s "$D" -q
```

The public check rebuilds the 031 roster, joins each choice to a verified fork, validates the 90-input commitment, unique billed calls, paired denominators and card. It cannot independently reconstruct the images or repeat inference. The 30 private `query-2.bin` packets are named `<original-query-sha256>.bin`. `python "$D/feedback.py" PRIVATE` regenerates all three image/prompt arms. A fresh authorized run uses `python "$D/run.py" PRIVATE NEW_OUT /path/to/python -u "$D/infer.py" CHECKPOINT` with CUDA hidden, `HF_HUB_OFFLINE=1`, and `OMP_NUM_THREADS=8`. `audit.py --export PRIVATE NEW_OUT` is for an empty output checkout only. The server needs PyTorch, Transformers, NumPy, Pillow, the exact 14-file 030 pin and the 031 prompt module. No remote service or paid gateway required.

The local IPC format uses placeholder package metadata, no official services. Only `policy.py` is the active child. It requests approved views and ordinary task/history/opening, sends indexed PNGs to a host-local model provider and closes without actions or a success declaration. The host checks decoded bytes against the selected input before inference. `gateway` is the metering category, **not** a network API bill. Profile gate and synthetic warm-ups are outside the 90 real calls. Elapsed times include neither paid coding tools nor simulated deployment. Do not import these answers into a live exam.
