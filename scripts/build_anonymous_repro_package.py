#!/usr/bin/env python3
"""Build the CPU-only anonymous reproduction package for the VLA-Diag paper.

The package is deliberately artifact-first: it contains committed tables, figures,
audit scripts, and tests, but no checkpoints, private paths, simulator caches, or
sealed-task payloads. The build refuses to proceed when the paper claim audit fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from verify_paper_claims_and_repro import ROOT, verify


PUBLIC_FILES = (
    "EXPERIMENT_PLAN.md",
    "scripts/verify_paper_claims_and_repro.py",
    "scripts/build_anonymous_repro_package.py",
    "scripts/render_cross_model_figure4.py",
    "tests/test_paper_claims_and_repro.py",
    "paper/README.md",
    "paper/main.tex",
    "experiments/shared/vla-diag-four-suite-core-probes/README.md",
    "experiments/shared/vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json",
    "experiments/shared/vla-diag-four-suite-core-probes/feasibility_audit_summary.json",
    "experiments/shared/vla-diag-known-fault-calibration/README.md",
    "experiments/shared/vla-diag-known-fault-calibration/calibration_summary.json",
    "experiments/shared/vla-diag-known-fault-calibration/confusion_matrix_9x9.csv",
    "experiments/shared/vla-diag-known-fault-calibration/figure3_blind_calibration_confusion.svg",
    "experiments/shared/vla-diag-multimodel-and-pace/README.md",
    "experiments/shared/vla-diag-multimodel-and-pace/multimodel_audit_manifest.json",
    "experiments/shared/vla-diag-multimodel-and-pace/table1_multidim_capabilities.csv",
    "experiments/shared/vla-diag-multimodel-and-pace/table1_multidim_capabilities.md",
    "experiments/shared/vla-diag-multimodel-and-pace/table2_stage7_pace_closed_loop.csv",
    "experiments/shared/vla-diag-multimodel-and-pace/table2_stage7_pace_closed_loop.md",
    "experiments/shared/vla-diag-multimodel-and-pace/diagnostic_cards_overview.svg",
    "experiments/shared/vla-diag-multimodel-and-pace/figure4_cross_model_diagnostic_separation.svg",
    "experiments/shared/vla-diag-multimodel-and-pace/figure5_stage7_pace_tradeoff.svg",
    "experiments/shared/vla-diag-multimodel-and-pace/rank_stability_audit.json",
    "experiments/shared/vla-diag-stage8-13arm-audit/README.md",
    "experiments/shared/vla-diag-stage8-13arm-audit/build_stage8_13arm_audit.py",
    "experiments/shared/vla-diag-stage8-13arm-audit/stage8_13arm_unified_audit.json",
    "experiments/shared/vla-diag-stage8-13arm-audit/table3_stage8_13arm_full.csv",
    "experiments/shared/vla-diag-stage8-13arm-audit/table3_stage8_13arm_full.md",
)


PAPER_BINDINGS = (
    {
        "id": "Table 1",
        "status": "BOUND",
        "artifacts": ["experiments/shared/vla-diag-multimodel-and-pace/table1_multidim_capabilities.csv"],
        "claim": "Eight-model multidimensional diagnostic card matrix.",
    },
    {
        "id": "Table 2",
        "status": "BOUND",
        "artifacts": ["experiments/shared/vla-diag-multimodel-and-pace/table2_stage7_pace_closed_loop.csv"],
        "claim": "Stage 7 lockstep versus Pace-Budgeted paired closed-loop results.",
    },
    {
        "id": "Table 3",
        "status": "BOUND",
        "artifacts": ["experiments/shared/vla-diag-stage8-13arm-audit/table3_stage8_13arm_full.csv"],
        "claim": "All 13 Stage 8 arms, clean retention, recovery, contact hygiene, and dual gate.",
    },
    {
        "id": "Figure 1",
        "status": "BLOCKED",
        "artifacts": [],
        "claim": "The plan calls for the pi0-fast original-layout versus swapped-layout contrast.",
        "note": "No current committed figure artifact is bound to this exact claim; do not reuse the old outline's number without a source artifact.",
    },
    {
        "id": "Figure 2",
        "status": "BOUND",
        "artifacts": ["experiments/shared/vla-diag-multimodel-and-pace/diagnostic_cards_overview.svg"],
        "claim": "Diagnostic Card overview and multidimensional capability view.",
    },
    {
        "id": "Figure 3",
        "status": "BOUND",
        "artifacts": ["experiments/shared/vla-diag-known-fault-calibration/figure3_blind_calibration_confusion.svg"],
        "claim": "Known-fault blind calibration confusion matrix.",
    },
    {
        "id": "Figure 4",
        "status": "BOUND",
        "artifacts": ["experiments/shared/vla-diag-multimodel-and-pace/figure4_cross_model_diagnostic_separation.svg"],
        "claim": "Cross-model diagnostic separation figure in the final architecture.",
    },
    {
        "id": "Figure 5",
        "status": "BOUND",
        "artifacts": ["experiments/shared/vla-diag-multimodel-and-pace/figure5_stage7_pace_tradeoff.svg"],
        "claim": "Stage 7 physical cadence trade-off.",
    },
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build(output_dir: Path, zip_path: Path | None = None) -> dict[str, Any]:
    audit = verify(ROOT)
    if audit["status"] != "PASS":
        raise RuntimeError(f"Paper claim audit failed with {audit['fail_count']} failures")

    output_dir.mkdir(parents=True, exist_ok=True)
    files: list[dict[str, Any]] = []
    for relative in PUBLIC_FILES:
        source = ROOT / relative
        if not source.is_file():
            raise FileNotFoundError(source)
        destination = output_dir / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        files.append({
            "path": relative,
            "sha256": sha256(source),
            "bytes": source.stat().st_size,
        })

    claim_to_artifact = {
        "schema_version": "vla-diag-claim-to-artifact-v1",
        "audit_status": audit["status"],
        "audit_pass_count": audit["pass_count"],
        "audit_fail_count": audit["fail_count"],
        "machine_claims": audit["checks"],
        "paper_bindings": list(PAPER_BINDINGS),
    }
    (output_dir / "claim_to_artifact.json").write_text(
        json.dumps(claim_to_artifact, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (output_dir / "paper_claim_audit.json").write_text(
        json.dumps(audit, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    readme = """# VLA-Diag Anonymous Reproduction Package

This package contains public, machine-checkable artifacts for the VLA-Diag paper.
It contains no checkpoints, private paths, simulator caches, or sealed-task payloads.

## CPU-only checks

```bash
python scripts/verify_paper_claims_and_repro.py
python -m unittest tests.test_paper_claims_and_repro -v
python experiments/shared/vla-diag-stage8-13arm-audit/build_stage8_13arm_audit.py
```

`claim_to_artifact.json` is the source of truth for which planned tables and figures
are bound to committed artifacts. `BLOCKED` bindings are intentionally not filled by
legacy numbers or unverified claims.
"""
    (output_dir / "README.md").write_text(readme, encoding="utf-8", newline="\n")

    manifest = {
        "schema_version": "vla-diag-anonymous-repro-package-v1",
        "audit_status": audit["status"],
        "sealed_holdout_policy": "libero_object tasks 7-9 remain sealed",
        "files": files,
        "generated_files": ["README.md", "claim_to_artifact.json", "paper_claim_audit.json"],
        "paper_bindings": list(PAPER_BINDINGS),
    }
    manifest_path = output_dir / "MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")

    if zip_path is not None:
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(output_dir.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(output_dir).as_posix())

    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/anonymous_repro_package")
    parser.add_argument("--zip", dest="zip_path", type=Path, help="Also write a zip archive at this path.")
    args = parser.parse_args()
    result = build(args.output_dir, args.zip_path)
    print(json.dumps({"status": result["audit_status"], "files": len(result["files"]), "output_dir": str(args.output_dir)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
