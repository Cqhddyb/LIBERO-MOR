#!/usr/bin/env python3
"""Plan or execute bounded paired evaluations for the registered VLA models.

The command is intentionally conservative: without ``--execute`` it only
validates the registry/config and writes a plan.  With ``--execute`` it calls
the existing ``evaluate_vla.py`` interface once per model, preserving the
benchmark manifest and environment implementation.  Full-scale runs require
an explicit ``--allow-large-run`` and are not part of the model-interface
phase.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from libero.libero.benchmark.models import canonical_model_id  # noqa: E402
from libero.libero.benchmark.models.base import checkpoint_provenance  # noqa: E402
from libero.libero.benchmark.models.registry import (  # noqa: E402
    compatibility_report,
    create_registered_policy,
    load_model_registry,
    registry_model_spec,
)


def _yaml_load(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("PyYAML is required to read multimodel config") from exc
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, Mapping):
        raise ValueError(f"multimodel config must be a mapping: {path}")
    return dict(value)


def _model_entries(config: Mapping[str, Any]) -> list[dict[str, Any]]:
    values = config.get("models", [])
    if not isinstance(values, list) or not values:
        raise ValueError("multimodel config requires a non-empty models list")
    output = []
    for value in values:
        if isinstance(value, str):
            output.append({"id": canonical_model_id(value), "kwargs": {}})
        elif isinstance(value, Mapping):
            model = value.get("id", value.get("model", value.get("name")))
            if not model:
                raise ValueError(f"model entry has no id: {value}")
            kwargs = value.get("kwargs", value.get("model_kwargs", {}))
            if not isinstance(kwargs, Mapping):
                raise ValueError(f"model {model!r} kwargs must be a mapping")
            output.append({
                "id": canonical_model_id(str(model)),
                "checkpoint": value.get("checkpoint"),
                "adapter_target": value.get("adapter_target"),
                "kwargs": dict(kwargs),
            })
        else:
            raise ValueError(f"invalid model entry: {value!r}")
    ids = [item["id"] for item in output]
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate models in config: {ids}")
    return output


def _plan(
    config: Mapping[str, Any], registry: Mapping[str, Any], registry_path: Path,
    *, output_dir: Path, checkpoint_overrides: Mapping[str, str], max_episodes: int,
) -> dict[str, Any]:
    evaluation = config.get("evaluation", {})
    if not isinstance(evaluation, Mapping):
        raise ValueError("evaluation must be a mapping")
    benchmark = config.get("benchmark", {})
    if not isinstance(benchmark, Mapping):
        raise ValueError("benchmark must be a mapping")
    manifest = Path(str(benchmark.get("manifest", ROOT / "benchmark_manifest.json"))).expanduser()
    if not manifest.is_absolute():
        manifest = (ROOT / manifest).resolve()
    if not manifest.exists():
        raise FileNotFoundError(manifest)
    plans = []
    provenance_dir = output_dir / "provenance"
    provenance_dir.mkdir(parents=True, exist_ok=True)
    for item in _model_entries(config):
        model_id = item["id"]
        spec = registry_model_spec(registry, model_id)
        checkpoint = item.get("checkpoint") or checkpoint_overrides.get(model_id) or spec.get("checkpoint")
        kwargs = dict(item.get("kwargs", {}))
        if item.get("adapter_target"):
            kwargs.setdefault("adapter_target", item["adapter_target"])
        plan = {
            "model_id": model_id,
            "name": str(spec["name"]),
            "type": str(spec["type"]),
            "checkpoint": str(checkpoint) if checkpoint else None,
            "adapter_target": kwargs.get("adapter_target", spec.get("adapter_target") or None),
            "output": str(output_dir / f"{model_id}.jsonl"),
            "max_episodes": int(max_episodes),
            "condition": str(evaluation.get("condition", "paired")),
            "paired": bool(evaluation.get("paired", True)),
        }
        plan["command"] = [
            sys.executable, "scripts/evaluate_vla.py", "--policy", model_id,
            "--manifest", str(manifest), "--max-episodes", str(max_episodes),
            "--condition", str(plan["condition"]), "--output", plan["output"],
        ]
        if checkpoint:
            plan["command"] += ["--checkpoint", str(checkpoint)]
        if plan["adapter_target"]:
            plan["command"] += ["--policy-target", str(plan["adapter_target"])]
        if kwargs:
            plan["command"] += ["--policy-kwargs", json.dumps(kwargs, sort_keys=True)]
        provenance = checkpoint_provenance(
            str(spec["name"]), checkpoint, source=spec.get("source"),
            commit=spec.get("commit"), root=spec.get("source_root"),
        )
        provenance_path = provenance_dir / f"{model_id}.json"
        provenance_path.write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        plan["provenance"] = str(provenance_path)
        plans.append(plan)
    return {
        "schema_version": "multimodel-evaluation-plan-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "registry": str(registry_path),
        "manifest": str(manifest),
        "rollouts_run": False,
        "models": plans,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs" / "full_multimodel_eval.yaml"))
    parser.add_argument("--registry", default=str(ROOT / "configs" / "model_registry.yaml"))
    parser.add_argument("--output-dir", default=str(ROOT / "results" / "multimodel"))
    parser.add_argument("--plan", default="", help="Plan JSON path (default: output-dir/plan.json)")
    parser.add_argument("--report", default="", help="Compatibility report path (default: output-dir/model_compatibility_report.json)")
    parser.add_argument("--checkpoint", action="append", default=[], metavar="MODEL=PATH")
    parser.add_argument("--max-episodes", type=int, default=0, help="Bounded episodes per model; config value when zero")
    parser.add_argument("--execute", action="store_true", help="Run bounded model evaluations")
    parser.add_argument("--allow-large-run", action="store_true")
    parser.add_argument("--headless-backend", choices=("auto", "egl", "osmesa", "xvfb"), default="auto")
    parser.add_argument("--gpu", type=int, default=None)
    args = parser.parse_args()

    config_path = Path(args.config).expanduser().resolve()
    registry_path = Path(args.registry).expanduser().resolve()
    config = _yaml_load(config_path)
    registry = load_model_registry(registry_path)
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    overrides = {}
    for value in args.checkpoint:
        if "=" not in value:
            raise ValueError("--checkpoint must be MODEL_ID=PATH")
        model, path = value.split("=", 1)
        overrides[canonical_model_id(model)] = path
    evaluation = config.get("evaluation", {})
    configured_max = int(evaluation.get("max_episodes", 1)) if isinstance(evaluation, Mapping) else 1
    max_episodes = int(args.max_episodes or configured_max)
    if max_episodes <= 0:
        raise ValueError("max_episodes must be positive")
    if max_episodes > 32 and not args.allow_large_run:
        raise ValueError("bounded multimodel execution is capped at 32 episodes; use --allow-large-run explicitly")

    report_path = Path(args.report).expanduser().resolve() if args.report else output_dir / "model_compatibility_report.json"
    report = compatibility_report(registry, registry_path=registry_path, checkpoint_overrides=overrides)
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    plan = _plan(config, registry, registry_path, output_dir=output_dir, checkpoint_overrides=overrides, max_episodes=max_episodes)
    plan_path = Path(args.plan).expanduser().resolve() if args.plan else output_dir / "plan.json"
    plan_path.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if not args.execute:
        print(json.dumps({
            "status": "planned", "models": len(plan["models"]),
            "plan": str(plan_path), "compatibility_report": str(report_path),
            "rollouts_run": False,
        }, indent=2, sort_keys=True))
        return 0

    for model in plan["models"]:
        command = [str(ROOT / "scripts" / "run_headless.py"), "--backend", args.headless_backend]
        if args.gpu is not None:
            command += ["--gpu", str(args.gpu)]
        command += ["--", *model["command"]]
        print("+", " ".join(shlex.quote(value) for value in command), flush=True)
        subprocess.run(command, cwd=str(ROOT), check=True)
    plan["rollouts_run"] = True
    plan_path.write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, ImportError, RuntimeError, ValueError) as exc:
        print(f"evaluate_multimodel: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2)
