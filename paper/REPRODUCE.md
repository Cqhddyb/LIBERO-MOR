# VLA-Diag | Anonymous score reconstruction

Run in a fresh extraction. The score check uses Python 3.10+ and NumPy (tested on the 2.x series); no network, GPU, model download, or simulator is needed. The environment must already provide NumPy. Files are UTF-8 with LF line endings. Do not auto-convert newlines on extraction.

```bash
python -I -B scripts/verify_paper_claims_and_repro.py
```

The checker validates the file inventory and then derives the outcomes again, without loading `recomputed.json` as an input. It exits nonzero on a mismatch. `claim_to_artifact.json` relates the figures and tables to the input files, hashes, denominators, scripts and limits of verification. `MANIFEST.json` lists the payload digests. These are consistency checks, not an independent timestamp or proof of authorship.

## What can be reproduced

* **Opening case:** group the four request/layout cells by source task and initial state; count terminal successes and first-grasp sequences. This historical sample is separate from the main table.
* **Native policies:** walk the 560 manifest rows in order per policy. `ledger.json` stores binary strict scores or `-` for a non-consuming interface. Recheck the mask, counts, quartet cells, bootstrap intervals, paired transitions and leave-one-suite-out ranks. The card projections omit nonessential source identifiers. Original card hashes in the ledger identify the full cards, not these projections.
* **Pace:** restrict to the eight named tasks in the checker, initial states 0 through 2 and clean or approach-displacement conditions. Each of the four strings follows that order. Displayed changes are 100 times Pace minus Lockstep. Card `pace_drop_pp` is the opposite sign. The timing measurements, event funnels and CPU replay records are archived summaries; this package does not measure them anew.
* **Calibration:** run both released and earlier rules in temporary directories containing only the rule and anonymous evidence. Join predictions to labels after classification. The key is for synthetic calibration faults only. The legacy evidence field named `manifest_sha256` is the specification digest, not the full manifest digest. An identical set of clean development centroids makes the endpoint baseline a constant guess. Neither replay creates a new blinded trial.
* **Intervention:** recompute both gates from the 48-trial and 185-trial aggregate counts for every arm. Only 11 of 13 entries are interventions. The code does not train a policy or estimate prediction accuracy on a reserved set.
* **Tool agent:** verify identities, calls, waits and binary outcomes across two schedules. Command types are a post hoc summary. `tool.txt` is the original fixed instruction; runtime inputs and model weights are not included.

All numerical TeX fragments are regenerated in memory and compared with the supplied files. The comparison of prior work is qualitative. Textual interpretation and citations still require human judgment. This is not a release of images, action streams, model weights, full simulation code, human annotations or reserved tasks.

## Optional typesetting

Typesetting is separate from the offline score check. With Tectonic available, obtain the official ICML 2027 style archive separately. The script checks the exact archive digest before extracting the required styles. First use may require a TeX package download. Build only in a working copy, not in the directory used for a pristine extraction test.

```bash
python paper/build_paper.py --style-zip /path/to/icml2027.zip
```
