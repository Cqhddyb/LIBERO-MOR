#!/usr/bin/env python3
"""Inspect the registered VLA models without running MuJoCo or a policy.

Examples::

    python scripts/model_registry.py \
      --registry configs/model_registry.yaml \
      --report model_compatibility_report.json

The report is a preflight artifact.  It never loads model weights and never
modifies the benchmark manifest or environment.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from libero.libero.benchmark.models.registry import (  # noqa: E402
    compatibility_report,
    load_model_registry,
)


def _checkpoint_overrides(values: list[str]) -> dict[str, str]:
    output: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            raise ValueError("--checkpoint must be MODEL_ID=PATH")
        model, path = value.split("=", 1)
        if not model.strip() or not path.strip():
            raise ValueError("--checkpoint must contain a model id and path")
        output[model.strip()] = path.strip()
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default=str(ROOT / "configs" / "model_registry.yaml"))
    parser.add_argument("--report", default=str(ROOT / "model_compatibility_report.json"))
    parser.add_argument(
        "--checkpoint", action="append", default=[], metavar="MODEL=PATH",
        help="Override a registry checkpoint path; repeat for multiple models",
    )
    parser.add_argument("--stdout", action="store_true", help="Print the complete report")
    args = parser.parse_args()

    registry_path = Path(args.registry).expanduser().resolve()
    registry = load_model_registry(registry_path)
    report = compatibility_report(
        registry,
        registry_path=registry_path,
        checkpoint_overrides=_checkpoint_overrides(args.checkpoint),
    )
    report_path = Path(args.report).expanduser().resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {
        "status": "complete",
        "registry": str(registry_path),
        "report": str(report_path),
        "models": len(report["models"]),
        "ready_for_smoke": sum(item["status"] == "ready_for_smoke" for item in report["models"].values()),
        "blocked": sum(item["status"] != "ready_for_smoke" for item in report["models"].values()),
        "rollouts_run": False,
    }
    print(json.dumps(report if args.stdout else summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
