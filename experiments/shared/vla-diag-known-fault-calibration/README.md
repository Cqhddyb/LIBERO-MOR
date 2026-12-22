# VLA-Diag Known-Fault Blind Diagnostic Calibration (`P0-5`)

Implements the decoupled fault-injection, blind `Diagnostic Card` classification, cryptographic commitment verification, Endpoint-SR-only baseline comparison, multi-fault separation, abstention testing, and pure-CPU kinematic/contact spot-check specified in `EXPERIMENT_PLAN.md` (`v1.0`) Sections 1 & 2.

## Workflow

1. **Inject & Mask** (`calibration_spec_and_injector.py`): Runs closed-loop 7-D MuJoCo rollouts across all 4 suites + paired 20 Hz `Pace` closed-loop rollouts, writes anonymized `blind_evidence.json` + `commitment.json` + 40-episode pure-CPU kinematic/contact spot-check, and keeps `ground_truth_key.json` sealed in scratch.
2. **Blind Predict** (`blind_predict.py`): Reads **only** `blind_evidence.json` and emits locked `blind_predictions.json` for both `vla_diag_card` and `endpoint_sr_baseline`.
3. **Unseal & Score** (`unseal_and_score.py`): Verifies `sha256(ground_truth_key.json)` and `sha256(blind_evidence.json)` against `commitment.json`, publishes `unsealed_ground_truth_key.json`, `calibration_summary.json`, `confusion_matrix_9x9.csv`, and `figure3_blind_calibration_confusion.svg`.
