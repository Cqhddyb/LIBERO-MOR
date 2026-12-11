# Release validation

The isolated public snapshot was checked on 2026-11-13 using Python 3.10.
These checks validate the release, not a fresh reproduction of model scores.

The expanded README was checked again on 2026-11-15: all 23 links and 20 Bash
code blocks passed local-target/anchor and shell-syntax validation; 57 tests
and 5 subtests passed. The generated manifest retained the exact published
SHA256. CLI dry runs confirmed the documented counts: 1 clean + 5 perturbed
for the balanced mock example, 5 distinct clean cells for the filtered real
policy smoke selection, 36 clean + 972 perturbed for calibration, and
50 clean + 3,300 perturbed for one full suite. These documentation checks
did not load VLA weights or launch new GPU rollouts.

- Core tests: **57 passed**, plus **5 passed subtests**. They cover manifest
  reproducibility, execution contracts, policy interfaces, model/action
  adapters, calibration selection and paired statistics.
- Rebuilding the full manifest produced the exact published bytes. SHA256:
  `2b1caa800b6fd9fd6420fad15b0eef1a000919dd365327b8313ac53ba4ef2d89`.
- A mock-policy dry run planned one clean cell and five perturbed variants.
- A real headless MuJoCo/EGL integration smoke executed those six episodes
  for ten policy steps each, covering all five modalities. All six rows had
  `execution_valid: true` and were paired with the saved initial state.
- Paired analysis consumed the smoke JSONL and generated CSV tables, a JSON
  summary and PDF/PNG plots. Zero clean success correctly produced undefined
  (`null`) relative robustness rather than a fabricated score.

The mock policy uses zero actions; its zero success rate is expected and is
not evidence about any VLA checkpoint. No full benchmark, training or new
seven-model performance evaluation was run to prepare this release.

To repeat the data-only checks, configure project-local paths as described in
the README, then run:

```bash
python -m pytest -q
python scripts/verify_release.py
python scripts/generate_benchmark_manifest.py \
  --output outputs/manifest.json --verify-reproducibility
cmp benchmark_manifest.json outputs/manifest.json
```

`verify_release.py` checks the exact source snapshot. Intentional code edits
will require a new checksum inventory; they must not silently replace the
frozen evaluation protocol.
