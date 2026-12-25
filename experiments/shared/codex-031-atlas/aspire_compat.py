"""AT09z: a non-official ASPIRE-compatible boundary for Atlas RUA.

The RoboRSIBench ASPIRE adapter is an external policy runtime. Atlas only
borrows its observable integration boundaries: a policy entrypoint manifest,
host-owned observation permissions, frozen skill evidence and separated model
usage accounting. This module never imports or executes the external runtime.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from typing import Mapping

import aspire_profile


PROTOCOL = "atlas-rua-aspire-compat-v1"
ENTRYPOINT = "policy.py"
REQUIRED_FILES = (
    "policy.py",
    "ports.json",
    "prompts/main-agent-prompt.md",
    "prompts/subagent-prompt.md",
    "upstream/REVISION",
)
USAGE_SOURCES = ("gateway", "policy")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
REVISION_RE = re.compile(r"[0-9a-f]{7,64}\Z")
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")

# These are policy-facing names, not simulator handles. The physical host may
# expose a smaller subset for a particular trial, but never an undeclared key.
ATLAS_OBSERVATION_KEYS = (
    "exam/instruction",
    "exam/step_budget",
    "exam/frame",
    "exam/phase",
    "exam/simulation_time_s",
    "view/description",
    "view/arms",
    "view/front/rgb",
    "view/wrist/rgb",
)


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    raw = value if isinstance(value, bytes) else encode(value)
    return sha256(raw).hexdigest()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def _revision(value, name):
    need(type(value) is str and REVISION_RE.fullmatch(value) is not None, name)
    return value


def _sha(value, name):
    need(type(value) is str and SHA256_RE.fullmatch(value) is not None, name)
    return value


def _inside(root, relative):
    try:
        path = (root / relative).resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"missing regular file: {relative}") from exc
    need(path.is_file(), f"missing regular file: {relative}")
    need(path == root or root in path.parents, f"path escapes policy root: {relative}")
    return path


def _ports(root):
    path = _inside(root, "ports.json")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid ports.json") from exc
    need(type(value) is dict and value, "ports must be a non-empty object")
    ports = {}
    for name, port in value.items():
        need(type(name) is str and ID_RE.fullmatch(name) is not None, "invalid service name")
        need(type(port) is int and not isinstance(port, bool) and 1 <= port <= 65535,
             "invalid service port")
        ports[name] = port
    need(len(set(ports.values())) == len(ports), "service ports must be distinct")
    return dict(sorted(ports.items()))


def _policy_entrypoint(root):
    path = _inside(root, ENTRYPOINT)
    text = path.read_text(encoding="utf-8")
    need(re.search(r"\bclass\s+Policy\s*\([^)]*BasePolicy[^)]*\)", text) is not None,
         "policy.py must declare Policy(BasePolicy)")
    return text


def _keys(keys):
    need(type(keys) in (list, tuple) and keys, "empty observation permission set")
    need(all(type(key) is str for key in keys), "invalid observation key")
    need(len(set(keys)) == len(keys), "duplicate observation key")
    need(set(keys) <= set(ATLAS_OBSERVATION_KEYS), "observation key is not host-authorized")
    return list(keys)


def build_manifest(policy_root, *, upstream_revision, adapter_revision,
                   observation_keys, policy_id=None):
    """Build a path-independent manifest for a RoboRSIBench-like policy tree."""
    root = Path(policy_root).resolve(strict=True)
    need(root.is_dir(), "policy root is not a directory")
    upstream_revision = _revision(upstream_revision, "invalid upstream revision")
    adapter_revision = _revision(adapter_revision, "invalid adapter revision")
    keys = _keys(observation_keys)
    entry = _policy_entrypoint(root)
    ports = _ports(root)
    revision_file = _inside(root, "upstream/REVISION")
    pinned_revision = revision_file.read_text(encoding="utf-8").strip()
    need(pinned_revision == upstream_revision, "upstream revision file mismatch")
    files = {}
    for relative in REQUIRED_FILES:
        path = _inside(root, relative)
        files[relative] = digest(path.read_bytes())
    manifest = {
        "protocol": PROTOCOL,
        "official_compatibility": False,
        "entrypoint": ENTRYPOINT,
        "upstream_revision": upstream_revision,
        "adapter_revision": adapter_revision,
        "policy_id": policy_id if policy_id is not None else digest(entry.encode()),
        "observation_keys": keys,
        "services": ports,
        "files": files,
    }
    need(type(manifest["policy_id"]) is str and manifest["policy_id"], "invalid policy id")
    manifest["manifest_sha256"] = digest(manifest)
    return manifest


def validate_manifest(manifest):
    need(type(manifest) is dict and manifest.get("protocol") == PROTOCOL, "wrong manifest protocol")
    need(manifest.get("official_compatibility") is False, "official compatibility cannot be claimed")
    need(manifest.get("entrypoint") == ENTRYPOINT, "wrong policy entrypoint")
    _revision(manifest.get("upstream_revision"), "invalid upstream revision")
    _revision(manifest.get("adapter_revision"), "invalid adapter revision")
    need(type(manifest.get("policy_id")) is str and manifest["policy_id"], "invalid policy id")
    _keys(manifest.get("observation_keys"))
    services = manifest.get("services")
    need(type(services) is dict and services, "missing services")
    ports = []
    for name, port in services.items():
        need(type(name) is str and ID_RE.fullmatch(name) is not None, "invalid service name")
        need(type(port) is int and not isinstance(port, bool) and 1 <= port <= 65535,
             "invalid service port")
        ports.append(port)
    need(len(set(ports)) == len(ports), "service ports must be distinct")
    files = manifest.get("files")
    need(type(files) is dict and set(files) == set(REQUIRED_FILES), "wrong manifest file set")
    for relative, value in files.items():
        need(type(relative) is str and relative in REQUIRED_FILES, "unknown manifest file")
        _sha(value, f"invalid file digest: {relative}")
    expected = dict(manifest)
    actual = expected.pop("manifest_sha256", None)
    _sha(actual, "invalid manifest digest")
    need(actual == digest(expected), "manifest digest drift")
    return True


@dataclass(frozen=True)
class SkillRead:
    name: str
    sha256: str
    phase: str
    frame: int

    def as_dict(self):
        return {"name": self.name, "sha256": self.sha256, "phase": self.phase, "frame": self.frame}


class FrozenSkills:
    """Content-addressed skill store with explicit read evidence."""

    def __init__(self, skills: Mapping[str, str]):
        need(type(skills) is dict and skills, "skills must be a non-empty object")
        self._skills = {}
        for name, text in skills.items():
            need(type(name) is str and ID_RE.fullmatch(name) is not None, "invalid skill name")
            need(type(text) is str and text, "invalid skill content")
            self._skills[name] = text
        self._frozen = False
        self._manifest = None
        self._reads = []

    def freeze(self):
        need(not self._frozen, "skills already frozen")
        entries = [{"name": name, "sha256": digest(text.encode()), "bytes": len(text.encode())}
                   for name, text in sorted(self._skills.items())]
        self._manifest = {"skills": entries, "manifest_sha256": digest(entries)}
        self._frozen = True
        return json.loads(json.dumps(self._manifest))

    def replace(self, name, text):
        need(not self._frozen, "skills are frozen")
        need(type(name) is str and ID_RE.fullmatch(name) is not None and type(text) is str and text,
             "invalid skill replacement")
        self._skills[name] = text

    def read(self, name, *, phase, frame):
        need(self._frozen, "skills must be frozen before delivery")
        need(name in self._skills, "unknown skill")
        need(phase in aspire_profile.PHASES, "invalid skill read phase")
        need(type(frame) is int and frame >= 0, "invalid skill read frame")
        entry = next(item for item in self._manifest["skills"] if item["name"] == name)
        event = SkillRead(name, entry["sha256"], phase, frame)
        self._reads.append(event)
        return self._skills[name], event.as_dict()

    def manifest(self):
        need(self._frozen, "skills are not frozen")
        return json.loads(json.dumps(self._manifest))

    def reads(self):
        return [item.as_dict() for item in self._reads]

    def audit(self):
        need(self._frozen, "skills are not frozen")
        for event in self._reads:
            entry = next(item for item in self._manifest["skills"] if item["name"] == event.name)
            need(event.sha256 == entry["sha256"], "skill read digest drift")
        return {"manifest": self.manifest(), "reads": self.reads(),
                "read_skills": len(self._reads)}


def adapt_operation(request, phase):
    """Validate a worker operation while keeping the ASPIRE-shaped lifecycle."""
    aspire_profile.validate_request(request, phase)
    need("python" not in request and "code" not in request and "program" not in request,
         "arbitrary program payload is not accepted")
    return {"protocol": PROTOCOL, "phase": phase, "operation": request["op"],
            "request": json.loads(json.dumps(request))}


def validate_usage(usage):
    """Validate separated gateway/policy billing without double declaration."""
    need(type(usage) is dict and set(usage) == {"by_source"}, "invalid usage ledger shape")
    by_source = usage["by_source"]
    need(type(by_source) is dict and set(by_source) <= set(USAGE_SOURCES), "invalid usage source")
    seen = set()
    totals = {source: {"calls": 0, "tokens": 0, "latency_ms": 0.0} for source in USAGE_SOURCES}
    for source, rows in by_source.items():
        need(type(rows) is list, "usage rows must be a list")
        for row in rows:
            need(type(row) is dict and set(row) == {
                "call_id", "source", "prompt_sha256", "response_sha256", "tokens", "latency_ms"},
                 "invalid usage row")
            need(row["source"] == source and type(row["call_id"]) is str
                 and ID_RE.fullmatch(row["call_id"]) is not None,
                 "usage source or call id mismatch")
            need(row["call_id"] not in seen, "duplicate or double-counted call id")
            seen.add(row["call_id"])
            _sha(row["prompt_sha256"], "invalid prompt digest")
            _sha(row["response_sha256"], "invalid response digest")
            need(type(row["tokens"]) is int and not isinstance(row["tokens"], bool)
                 and row["tokens"] >= 0, "invalid token count")
            need(type(row["latency_ms"]) in (int, float) and not isinstance(row["latency_ms"], bool)
                 and math.isfinite(row["latency_ms"]) and row["latency_ms"] >= 0,
                 "invalid latency")
            totals[source]["calls"] += 1
            totals[source]["tokens"] += row["tokens"]
            totals[source]["latency_ms"] += float(row["latency_ms"])
    return {"calls": len(seen), "by_source": totals}


def validate_receipt(receipt, *, manifest=None, instruction=None):
    """Verify the independent-check boundary for an Atlas-compatible receipt."""
    aspire_profile.verify(receipt, instruction=instruction)
    if manifest is not None:
        validate_manifest(manifest)
        need(receipt.get("manifest_sha256") == manifest["manifest_sha256"], "manifest mismatch")
    usage = receipt.get("model_usage")
    need(usage is not None, "missing model usage ledger")
    validate_usage(usage)
    check = receipt.get("independent_check")
    need(type(check) is dict and type(check.get("passed")) is bool, "missing independent check")
    return True


def plan():
    return {
        "protocol": PROTOCOL,
        "official_compatibility": False,
        "entrypoint": ENTRYPOINT,
        "required_files": list(REQUIRED_FILES),
        "observation_keys": list(ATLAS_OBSERVATION_KEYS),
        "usage_sources": list(USAGE_SOURCES),
        "borrowed_boundaries": ["policy_entrypoint", "playground_exam", "skill_freeze",
                                "authorized_observation", "separated_model_usage"],
        "not_imported": ["official_runtime", "BEHAVIOR-1K_tasks", "Codex_gateway",
                         "arbitrary_python", "physical_score"],
    }


def self_test():
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as name:
        root = Path(name)
        (root / "prompts").mkdir()
        (root / "upstream").mkdir()
        (root / "policy.py").write_text("class Policy(BasePolicy):\n    pass\n", encoding="utf-8")
        (root / "ports.json").write_text('{"contact_graspnet":8115,"sam3":8114}', encoding="utf-8")
        for relative in ("prompts/main-agent-prompt.md", "prompts/subagent-prompt.md"):
            (root / relative).write_text("read-only prompt\n", encoding="utf-8")
        (root / "upstream/REVISION").write_text("fa00f0e\n", encoding="utf-8")
        manifest = build_manifest(root, upstream_revision="fa00f0e", adapter_revision="fb72245",
                                  observation_keys=("exam/instruction", "view/front/rgb"))
        validate_manifest(manifest)

    skills = FrozenSkills({"grasp-v1": "Check the view before grasp."})
    frozen = skills.freeze()
    text, event = skills.read("grasp-v1", phase="playground", frame=4)
    need(text.startswith("Check"), "skill content drift")
    need(event["sha256"] == frozen["skills"][0]["sha256"], "skill receipt drift")
    need(skills.audit()["read_skills"] == 1, "missing skill read")

    operation = adapt_operation({"op": "done"}, "exam")
    need(operation["operation"] == "done", "operation adaptation drift")
    usage = {"by_source": {
        "gateway": [{"call_id": "gateway:1", "source": "gateway",
                      "prompt_sha256": "a" * 64, "response_sha256": "b" * 64,
                      "tokens": 10, "latency_ms": 2.5}],
        "policy": [{"call_id": "policy:1", "source": "policy",
                    "prompt_sha256": "c" * 64, "response_sha256": "d" * 64,
                    "tokens": 4, "latency_ms": 1.25}],
    }}
    totals = validate_usage(usage)
    need(totals["calls"] == 2 and totals["by_source"]["policy"]["tokens"] == 4,
         "usage audit drift")
    return {
        "protocol": PROTOCOL,
        "status": "passed",
        "manifest_verified": True,
        "skill_read_verified": True,
        "usage_sources_verified": list(USAGE_SOURCES),
        "arbitrary_code_execution": False,
        "official_compatibility": False,
        "physical_trials": 0,
        "model_scores": 0,
    }


if __name__ == "__main__":
    print(json.dumps(self_test(), indent=2))
