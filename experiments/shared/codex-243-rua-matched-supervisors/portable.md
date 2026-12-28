# Six menus, two supervisors, identical hand-backs

Verify the ZIP SHA-256 using the separate published value **before** running anything. In a fresh extracted directory with Python 3.10 or later run:

```sh
python -B -I -S verify243.py
```

No passwords, network, packages, GPU, images, simulator or model calls are needed. `-B` avoids creating extra files in the verified folder. The program checks the file inventory, reconstructs the prompts and per-question commitments, verifies the archived answers and nested clocks, and calculates the paired table in two ways. This does not re-render images, attest to a worker or reproduce physics. The earlier HOLD archive supplies the cohort and image commitments. No new physical retry outcomes are included.

`screened` is 126 hand-backs from 63 paired starts; `outside_prior` is the overlapping subset after removing six earlier starts. Do not pool them. The original 68-start score is withheld. Left is Qwen3-VL-2B-Instruct and right is Qwen3-VL-8B-Instruct. A row in the transition matrix is the left action; a column is the right action. Each worker chooses among HOLD (zero arm increments, last gripper sign), SAME (restart the previous skill) and SWITCH (restart the other skill). Only the order in the final menu line changes. Positions 1, 2 and 3 have different meanings under each permutation.

* `fixed_action`: same word on all six menus; `fixed_position`: same list position on all six. These are stability controls, not accuracy.
* `majority_else_hold`: four or more votes wins. Otherwise, fall back to HOLD. `fallback` counts only this latter case, not explicit HOLD majorities. An invalid reply makes the vote unresolved. `both_majorities` excludes every fallback or unresolved vote.
* `added_retry`, `removed_retry` and `changed_controller` are **paired decisions**, not observed policy calls. Read the complete 3×3 tables and matched gray-image contrasts in `codex-243-rua-matched-supervisors/comparison.json`. Reuse and host/worker times are accounted for separately. The worker clock is within the host wait. A six-vote decision costs six observed calls, before gray controls.

For a new panel use `scripts/vla_diag_rua_unselected.py freeze sample`, where `sample/returns.json` has `schema` equal to `rua-unlabelled-handbacks-v1` and a nonempty `returns` list. Each entry contains `motion` (unique history SHA-256), `instruction` (plain text), `horizon` (280), and `rgb` (two SHA-256 digests, front then wrist). Include both raw RGB files per return, named by the digest plus `.rgb` (256×256×3 bytes each, uint8). Keep the resulting pin independently. Only allow trusted workers to see the text and images, never the history or outcome. With two complete answer files from the registered workers, run:

```sh
python -B -I -S scripts/vla_diag_rua_matched_choices.py sample --pin "$PIN" --left first/session/answers.json --right second/session/answers.json
```

Never issue an unresolved question twice. Hold the profiles, input permissions and budgets fixed independently. These measurements do not establish visual understanding, online deployment latency or a causal effect of model size.
