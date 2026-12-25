"""ASPIRE evidence gate for a trusted VLA-Diag RUA pilot.

RoboRSIBench's ASPIRE lifecycle is useful for RUA evaluation because it makes
the development-to-exam boundary observable.  This module verifies the
evidence that must accompany a physical pilot without importing ASPIRE's task
scorer or changing VLA-Diag's denominator:

* an official-format policy tree pinned to the expected upstream revision;
* a Playground frozen-manifest receipt carried unchanged into Exam;
* a plan artifact with explicit source and dependency information; and
* a model-usage ledger with separate gateway and policy accounting.

The physical host, independent Check, replay, and score boundary remain owned
by ``codex-036-rua-aspire-interop``.  This module only adds the ASPIRE
evidence gate around that pilot receipt.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
EXTERNAL = HERE.parent / "codex-033-rua-aspire"
INTEROP = HERE.parent / "codex-036-rua-aspire-interop"
for path in (EXTERNAL, INTEROP):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))
import aspire_external as external
import aspire_run as interop


PROTOCOL = "vla-diag-rua-aspire-evidence-v1"
EVIDENCE_PILOT_PROTOCOL = "vla-diag-rua-aspire-evidence-pilot-v1"
UPSTREAM_REVISION = external.ASPIRE_UPSTREAM_REVISION
REQUIRED_ARTIFACTS = (
    "plan.json",
    "model-usage.json",
    "behavior/frozen-manifest.sha256",
)
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_RELATIVE = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\Z")


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode()


def digest(value):
    raw = value if isinstance(value, bytes) else encode(value)
    return sha256(raw).hexdigest()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def _sha(value, name):
    need(type(value) is str and SHA256.fullmatch(value) is not None, name)
    return value


def _safe_relative(value, name):
    need(type(value) is str and SAFE_RELATIVE.fullmatch(value) is not None,
         name)
    return value


def _nonempty_text(value, name):
    need(type(value) is str and value.strip(), name)
    return value


def _load_json(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid JSON artifact: {path}") from exc
    return value, raw


def _inside(root, relative):
    relative = _safe_relative(relative, "invalid artifact path")
    root = Path(root).resolve(strict=True)
    path = (root / relative).resolve(strict=True)
    need(root in path.parents and path.is_file(),
         f"missing artifact: {relative}")
    return path


def contract():
    """Return the stable ASPIRE evidence contract."""
    return {
        "protocol": PROTOCOL,
        "evidence_pilot_protocol": EVIDENCE_PILOT_PROTOCOL,
        "upstream_revision": UPSTREAM_REVISION,
        "required_artifacts": list(REQUIRED_ARTIFACTS),
        "lifecycle": {
            "playground": [
                "coordinator_calls", "reset_calls", "revision_replays",
                "skill_writes", "submitted", "frozen_manifest_sha256",
                "skill_reads",
            ],
            "exam": [
                "started_from_frozen_manifest_sha256", "coordinator_calls",
                "reset_calls", "revision_replays", "skill_writes",
                "skill_reads",
            ],
        },
        "score_boundary": {
            "official_aspire_score_claimed": False,
            "native_vla_leaderboard": False,
            "physical_trials": 0,
            "model_scores": 0,
        },
    }


def _parse_frozen_manifest(raw):
    """Parse the sha256sum-style manifest written by ASPIRE submit()."""
    text = raw.decode("utf-8")
    entries = {}
    for line_number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        need(len(parts) == 2, f"invalid frozen manifest line {line_number}")
        value, name = parts
        if name.startswith("*"):
            name = name[1:]
        _sha(value, f"invalid frozen skill digest at line {line_number}")
        _safe_relative(name, f"invalid frozen skill path at line {line_number}")
        need(name not in entries, f"duplicate frozen skill path: {name}")
        entries[name] = value
    need(entries, "frozen manifest has no skill entries")
    return entries


def _validate_skill_reads(reads, *, phase, frozen_entries, manifest_sha256):
    need(type(reads) is list, f"{phase} skill reads must be a list")
    for row in reads:
        need(type(row) is dict and set(row) == {"name", "sha256", "phase", "frame"},
             f"invalid {phase} skill read")
        name = _safe_relative(row["name"], f"invalid {phase} skill name")
        _sha(row["sha256"], f"invalid {phase} skill digest")
        need(row["phase"] == phase, f"skill read phase mismatch: {name}")
        need(type(row["frame"]) is int and not isinstance(row["frame"], bool)
             and row["frame"] >= 0, f"invalid {phase} skill frame")
        need(name in frozen_entries and frozen_entries[name] == row["sha256"],
             f"skill read is not in frozen manifest: {name}")
    return True


def validate_lifecycle(lifecycle, *, frozen_manifest_raw):
    """Verify Playground submission and the immutable Exam starting point."""
    need(type(lifecycle) is dict and set(lifecycle) == {"playground", "exam"},
         "invalid ASPIRE lifecycle receipt")
    frozen_entries = _parse_frozen_manifest(frozen_manifest_raw)
    frozen_digest = digest(frozen_manifest_raw)

    playground = lifecycle["playground"]
    playground_fields = {
        "coordinator_calls", "reset_calls", "revision_replays", "skill_writes",
        "submitted", "frozen_manifest_sha256", "skill_reads",
    }
    need(type(playground) is dict and set(playground) == playground_fields,
         "invalid Playground lifecycle receipt")
    for key in playground_fields - {"submitted", "frozen_manifest_sha256", "skill_reads"}:
        need(type(playground[key]) is int and not isinstance(playground[key], bool)
             and playground[key] >= 0, f"invalid Playground count: {key}")
    need(playground["submitted"] is True, "Playground was not submitted")
    need(playground["frozen_manifest_sha256"] == frozen_digest,
         "Playground frozen manifest digest mismatch")
    _validate_skill_reads(playground["skill_reads"], phase="playground",
                          frozen_entries=frozen_entries,
                          manifest_sha256=frozen_digest)

    exam = lifecycle["exam"]
    exam_fields = {
        "started_from_frozen_manifest_sha256", "coordinator_calls", "reset_calls",
        "revision_replays", "skill_writes", "skill_reads",
    }
    need(type(exam) is dict and set(exam) == exam_fields,
         "invalid Exam lifecycle receipt")
    need(exam["started_from_frozen_manifest_sha256"] == frozen_digest,
         "Exam did not start from the submitted frozen manifest")
    for key in ("coordinator_calls", "reset_calls", "revision_replays", "skill_writes"):
        need(type(exam[key]) is int and not isinstance(exam[key], bool)
             and exam[key] == 0, f"Exam used forbidden lifecycle operation: {key}")
    _validate_skill_reads(exam["skill_reads"], phase="exam",
                          frozen_entries=frozen_entries,
                          manifest_sha256=frozen_digest)
    return {"frozen_manifest_sha256": frozen_digest,
            "frozen_skill_count": len(frozen_entries)}


def validate_plan_artifact(plan):
    """Require the plan's provenance and transfer dependencies to be explicit."""
    need(type(plan) is dict, "plan.json must contain an object")
    need("source" in plan and "dependencies" in plan,
         "plan.json must expose source and dependencies")
    source = plan["source"]
    need((type(source) is str and bool(source.strip())) or
         (type(source) in (dict, list) and bool(source)),
         "plan source is empty")
    dependencies = plan["dependencies"]
    need(type(dependencies) is list and all(
        (type(item) is str and bool(item.strip())) or type(item) is dict
        for item in dependencies), "invalid plan dependencies")
    if "protocol" in plan:
        need(plan["protocol"] in ("direct", "transfer"), "invalid plan protocol")
        if plan["protocol"] == "transfer":
            need(bool(dependencies), "transfer plan has no dependencies")
    return True


def validate_model_usage_artifact(usage):
    """Validate the documented model-usage split and return its totals."""
    return external.validate_model_usage(usage)


def verify_policy_tree(policy_root, manifest):
    """Rebuild the package manifest from live files and compare its digest."""
    external.validate_manifest(manifest)
    surface = manifest["surface_manifest"]
    rebuilt = external.build_manifest(
        policy_root,
        adapter_revision=manifest["adapter_revision"],
        requested_keys=surface["observation"]["requested"],
        available_keys=surface["observation"]["policy_available_keys"],
        policy_id=manifest["policy_id"],
    )
    need(rebuilt == manifest, "live ASPIRE policy tree differs from manifest")
    return True


def build_evidence_bundle(*, policy_root, artifact_root, manifest, run_plan,
                          trace, lifecycle, task, ipc, service_health, physical):
    """Build a score-separated receipt after all ASPIRE evidence gates pass."""
    verify_policy_tree(policy_root, manifest)
    interop.validate_run_plan(run_plan)
    external.validate_trace(trace, manifest=manifest)
    base_receipt = interop.build_pilot_receipt(
        manifest=manifest, run_plan=run_plan, trace=trace, task=task,
        ipc=ipc, service_health=service_health, physical=physical,
    )
    artifact_root = Path(artifact_root).resolve(strict=True)
    plan, plan_raw = _load_json(_inside(artifact_root, "plan.json"))
    usage, usage_raw = _load_json(_inside(artifact_root, "model-usage.json"))
    frozen_path = _inside(artifact_root, "behavior/frozen-manifest.sha256")
    frozen_raw = frozen_path.read_bytes().replace(b"\r\n", b"\n")
    validate_plan_artifact(plan)
    usage_totals = validate_model_usage_artifact(usage)
    lifecycle_summary = validate_lifecycle(lifecycle, frozen_manifest_raw=frozen_raw)
    need(usage == trace["model_usage"],
         "model-usage.json does not equal the Exam trace ledger")
    need(usage_totals == base_receipt["model_usage_totals"],
         "model-usage totals disagree with the Exam receipt")

    body = {
        "protocol": EVIDENCE_PILOT_PROTOCOL,
        "evidence_protocol": PROTOCOL,
        "base_pilot_receipt": base_receipt,
        "artifacts": {
            "plan_sha256": digest(plan_raw),
            "model_usage_sha256": digest(usage_raw),
            "frozen_manifest_sha256": digest(frozen_raw),
            "frozen_manifest_path": "behavior/frozen-manifest.sha256",
        },
        "plan": {
            "protocol": plan.get("protocol"),
            "source": plan["source"],
            "dependencies": plan["dependencies"],
        },
        "lifecycle": lifecycle,
        "lifecycle_summary": lifecycle_summary,
        "score_boundary": base_receipt["score_boundary"],
    }
    body["receipt_sha256"] = digest(body)
    return body


def validate_evidence_bundle(bundle):
    """Validate only the canonical bundle and its embedded pilot receipt."""
    return validate_evidence_bundle_shallow(bundle)


def validate_evidence_bundle_from_root(bundle, artifact_root):
    """Validate a persisted bundle against the three on-disk artifacts."""
    artifact_root = Path(artifact_root).resolve(strict=True)
    plan, plan_raw = _load_json(_inside(artifact_root, "plan.json"))
    usage, usage_raw = _load_json(_inside(artifact_root, "model-usage.json"))
    frozen_raw = _inside(artifact_root, "behavior/frozen-manifest.sha256").read_bytes()
    frozen_raw = frozen_raw.replace(b"\r\n", b"\n")
    validate_plan_artifact(plan)
    validate_model_usage_artifact(usage)
    lifecycle_summary = validate_lifecycle(bundle["lifecycle"],
                                           frozen_manifest_raw=frozen_raw)
    need(bundle["plan"]["source"] == plan["source"] and
         bundle["plan"]["dependencies"] == plan["dependencies"],
         "plan evidence differs from plan.json")
    need(bundle["artifacts"] == {
        "plan_sha256": digest(plan_raw),
        "model_usage_sha256": digest(usage_raw),
        "frozen_manifest_sha256": digest(frozen_raw),
        "frozen_manifest_path": "behavior/frozen-manifest.sha256",
    }, "evidence artifact digest mismatch")
    need(bundle["lifecycle_summary"] == lifecycle_summary,
         "lifecycle summary drift")
    need(usage == bundle["base_pilot_receipt"]["model_usage"],
         "persisted model usage differs from pilot receipt")
    validate_evidence_bundle_shallow(bundle)
    return True


def validate_evidence_bundle_shallow(bundle):
    """Validate a bundle without reading artifacts from disk."""
    fields = {
        "protocol", "evidence_protocol", "base_pilot_receipt", "artifacts",
        "plan", "lifecycle", "lifecycle_summary", "score_boundary",
        "receipt_sha256",
    }
    need(type(bundle) is dict and set(bundle) == fields,
         "invalid ASPIRE evidence bundle")
    body = dict(bundle)
    recorded = body.pop("receipt_sha256")
    need(recorded == digest(body), "ASPIRE evidence receipt digest drift")
    need(bundle["protocol"] == EVIDENCE_PILOT_PROTOCOL and
         bundle["evidence_protocol"] == PROTOCOL,
         "ASPIRE evidence protocol drift")
    interop.validate_pilot_receipt(bundle["base_pilot_receipt"])
    artifacts = bundle["artifacts"]
    need(type(artifacts) is dict and set(artifacts) == {
        "plan_sha256", "model_usage_sha256", "frozen_manifest_sha256",
        "frozen_manifest_path",
    }, "invalid evidence artifact summary")
    for key in ("plan_sha256", "model_usage_sha256", "frozen_manifest_sha256"):
        _sha(artifacts[key], f"invalid evidence artifact digest: {key}")
    need(artifacts["frozen_manifest_path"] == "behavior/frozen-manifest.sha256",
         "frozen manifest path drift")
    validate_plan_artifact(bundle["plan"])
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--contract", action="store_true")
    mode.add_argument("--verify", type=Path)
    parser.add_argument("--artifact-root", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.contract:
        print(json.dumps(contract(), indent=2, sort_keys=True))
        return
    if args.verify:
        bundle, raw = _load_json(args.verify)
        if args.artifact_root is None:
            validate_evidence_bundle_shallow(bundle)
        else:
            validate_evidence_bundle_from_root(bundle, args.artifact_root)
        need(encode(bundle) + b"\n" == raw, "evidence bundle bytes changed")
        print(json.dumps({"status": "passed", "receipt_sha256": digest(raw),
                          "physical_trials": 1, "model_scores": 1,
                          "native_vla_leaderboard": False}, sort_keys=True))


if __name__ == "__main__":
    main()
