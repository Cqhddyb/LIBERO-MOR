"""AT09ab: a strict Atlas surface for ASPIRE-shaped RUA policies.

This module adopts the useful public boundaries documented for RoboRSIBench
ASPIRE without importing its runtime or claiming official compatibility. The
Atlas host still owns the physical executor, the independent Check, and the
bounded declarative action language from :mod:`aspire_profile`.
"""
from __future__ import annotations

from hashlib import sha256
import json
import math
from pathlib import Path
import re

from aspire_compat import FrozenSkills
import aspire_profile


PROTOCOL = "atlas-rua-aspire-surface-v1"
ENTRYPOINT = "policy.py"
REQUIRED_DIRS = ("upstream", "aspire_runtime", "prompts")
REQUIRED_FILES = (
    "policy.py",
    "ports.json",
    "prompts/main-agent-prompt.md",
    "prompts/subagent-prompt.md",
    "upstream/REVISION",
)
SERVICE_START_POLICY = "host_manual_only"
PLAYGROUND_OPS = ("append", "revise", "repeat", "done", "give_up")
EXAM_OPS = ("append", "done", "give_up")
USAGE_SOURCES = ("gateway", "policy")
USAGE_METHODS = {
    "gateway": ("api.model.open", "api.model.coding"),
    "policy": ("api.model.request",),
}
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
REVISION_RE = re.compile(r"[0-9a-f]{7,64}\Z")
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")

# This is the Atlas host namespace. The final delivered set is recorded as
# policy_available_keys, mirroring the ASPIRE API boundary without exposing
# simulator handles or hidden labels.
OBSERVATION_KEYS = (
    "exam/instruction",
    "exam/step_budget",
    "exam/frame",
    "exam/phase",
    "exam/simulation_time_s",
    "view/description",
    "view/arms",
    "view/front/rgb",
    "view/front/depth",
    "view/front/calibration",
    "view/wrist/rgb",
    "view/wrist/depth",
    "view/wrist/calibration",
    "sensor/navigation/map",
    "robot/state",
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
    need(root in path.parents, f"path escapes policy root: {relative}")
    return path


def _directory(root, relative):
    try:
        path = (root / relative).resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"missing directory: {relative}") from exc
    need(path.is_dir(), f"missing directory: {relative}")
    need(root in path.parents, f"path escapes policy root: {relative}")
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


def _keys(keys, name):
    need(type(keys) in (list, tuple) and keys, f"empty {name}")
    need(all(type(key) is str for key in keys), f"invalid {name}")
    need(len(set(keys)) == len(keys), f"duplicate {name}")
    need(set(keys) <= set(OBSERVATION_KEYS), f"{name} contains an unauthorized key")
    return list(keys)


def _observation(requested, available):
    requested = _keys(requested, "requested observation keys")
    available = _keys(available, "policy_available_keys")
    need(set(available) <= set(requested),
         "policy_available_keys must be a subset of requested observation keys")
    return {"requested": requested, "policy_available_keys": available}


def build_manifest(policy_root, *, upstream_revision, adapter_revision,
                   requested_keys, available_keys=None, policy_id=None):
    """Build a path-independent manifest for the Atlas ASPIRE surface."""
    root = Path(policy_root).resolve(strict=True)
    need(root.is_dir(), "policy root is not a directory")
    upstream_revision = _revision(upstream_revision, "invalid upstream revision")
    adapter_revision = _revision(adapter_revision, "invalid adapter revision")
    for relative in REQUIRED_DIRS:
        _directory(root, relative)
    entry = _policy_entrypoint(root)
    ports = _ports(root)
    revision_file = _inside(root, "upstream/REVISION")
    pinned_revision = revision_file.read_text(encoding="utf-8").strip()
    need(pinned_revision == upstream_revision, "upstream revision file mismatch")
    observation = _observation(requested_keys,
                               requested_keys if available_keys is None else available_keys)
    files = {relative: digest(_inside(root, relative).read_bytes())
             for relative in REQUIRED_FILES}
    manifest = {
        "protocol": PROTOCOL,
        "official_compatibility": False,
        "service_start_policy": SERVICE_START_POLICY,
        "entrypoint": ENTRYPOINT,
        "upstream_revision": upstream_revision,
        "adapter_revision": adapter_revision,
        "policy_id": policy_id if policy_id is not None else digest(entry.encode()),
        "observation": observation,
        "services": ports,
        "files": files,
    }
    need(type(manifest["policy_id"]) is str and manifest["policy_id"], "invalid policy id")
    manifest["manifest_sha256"] = digest(manifest)
    return manifest


def validate_manifest(manifest):
    need(type(manifest) is dict and manifest.get("protocol") == PROTOCOL,
         "wrong manifest protocol")
    need(manifest.get("official_compatibility") is False,
         "official compatibility cannot be claimed")
    need(manifest.get("service_start_policy") == SERVICE_START_POLICY,
         "services must remain host-manual")
    need(manifest.get("entrypoint") == ENTRYPOINT, "wrong policy entrypoint")
    _revision(manifest.get("upstream_revision"), "invalid upstream revision")
    _revision(manifest.get("adapter_revision"), "invalid adapter revision")
    need(type(manifest.get("policy_id")) is str and manifest["policy_id"], "invalid policy id")
    observation = manifest.get("observation")
    need(type(observation) is dict and
         set(observation) == {"requested", "policy_available_keys"}, "invalid observation manifest")
    _observation(observation["requested"], observation["policy_available_keys"])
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
        _sha(value, f"invalid file digest: {relative}")
    expected = dict(manifest)
    actual = expected.pop("manifest_sha256", None)
    _sha(actual, "invalid manifest digest")
    need(actual == digest(expected), "manifest digest drift")
    return True


def validate_operation(request, phase):
    """Apply the documented phase boundary to Atlas's bounded action protocol."""
    need(phase in aspire_profile.PHASES, "invalid phase")
    need(type(request) is dict and type(request.get("op")) is str, "invalid operation")
    allowed = PLAYGROUND_OPS if phase == "playground" else EXAM_OPS
    op = request["op"]
    need(op in allowed, "operation is not allowed in this phase")
    if op in ("append", "revise"):
        aspire_profile.validate_request(request, "playground" if op == "revise" else phase)
    elif op == "repeat":
        need(set(request) == {"op"}, "repeat payload must be empty")
    else:
        need(set(request) in ({"op"}, {"op", "reason"}), "invalid declaration payload")
    return True


def validate_usage(usage):
    """Validate API method/source accounting without double charging."""
    need(type(usage) is dict and set(usage) == {"by_source"}, "invalid usage ledger shape")
    by_source = usage["by_source"]
    need(type(by_source) is dict and set(by_source) <= set(USAGE_SOURCES),
         "invalid usage source")
    seen = set()
    totals = {source: {"calls": 0, "tokens": 0, "latency_ms": 0.0}
              for source in USAGE_SOURCES}
    fields = {"call_id", "method", "source", "prompt_sha256", "response_sha256",
              "tokens", "latency_ms"}
    for source, rows in by_source.items():
        need(type(rows) is list, "usage rows must be a list")
        for row in rows:
            need(type(row) is dict and set(row) == fields, "invalid usage row")
            need(row["source"] == source and row["method"] in USAGE_METHODS[source],
                 "usage method/source mismatch")
            need(type(row["call_id"]) is str and ID_RE.fullmatch(row["call_id"]) is not None,
                 "invalid usage call id")
            need(row["call_id"] not in seen, "duplicate or double-counted call id")
            seen.add(row["call_id"])
            _sha(row["prompt_sha256"], "invalid prompt digest")
            _sha(row["response_sha256"], "invalid response digest")
            need(type(row["tokens"]) is int and not isinstance(row["tokens"], bool)
                 and row["tokens"] >= 0, "invalid token count")
            need(type(row["latency_ms"]) in (int, float)
                 and not isinstance(row["latency_ms"], bool)
                 and math.isfinite(row["latency_ms"]) and row["latency_ms"] >= 0,
                 "invalid latency")
            totals[source]["calls"] += 1
            totals[source]["tokens"] += row["tokens"]
            totals[source]["latency_ms"] += float(row["latency_ms"])
    return {"calls": len(seen), "by_source": totals}


def validate_skill_audit(audit):
    need(type(audit) is dict and set(audit) == {"manifest", "reads", "read_skills"},
         "invalid skill audit")
    manifest = audit["manifest"]
    need(type(manifest) is dict and set(manifest) == {"skills", "manifest_sha256"},
         "invalid skill manifest")
    skills = manifest["skills"]
    need(type(skills) is list and skills and manifest["manifest_sha256"] == digest(skills),
         "skill manifest digest drift")
    by_name = {}
    for entry in skills:
        need(type(entry) is dict and set(entry) == {"name", "sha256", "bytes"},
             "invalid skill entry")
        need(type(entry["name"]) is str and ID_RE.fullmatch(entry["name"]) is not None,
             "invalid skill name")
        _sha(entry["sha256"], "invalid skill digest")
        need(type(entry["bytes"]) is int and entry["bytes"] > 0, "invalid skill size")
        need(entry["name"] not in by_name, "duplicate skill name")
        by_name[entry["name"]] = entry
    reads = audit["reads"]
    need(type(reads) is list and type(audit["read_skills"]) is int
         and audit["read_skills"] == len(reads), "invalid skill reads")
    for event in reads:
        need(type(event) is dict and set(event) == {"name", "sha256", "phase", "frame"},
             "invalid skill read event")
        need(event["name"] in by_name and event["sha256"] == by_name[event["name"]]["sha256"],
             "skill read digest drift")
        need(event["phase"] in aspire_profile.PHASES
             and type(event["frame"]) is int and event["frame"] >= 0,
             "invalid skill read location")
    return True


def validate_trace(trace):
    """Validate a host receipt produced by an ASPIRE-shaped session."""
    fields = {"protocol", "phase", "events", "lifecycle", "skill_audit",
              "model_usage", "declaration", "independent_check", "autonomous_success"}
    need(type(trace) is dict and set(trace) == fields and trace["protocol"] == PROTOCOL,
         "invalid surface trace")
    phase = trace["phase"]
    need(phase in aspire_profile.PHASES and type(trace["events"]) is list,
         "invalid surface phase/events")
    lifecycle = trace["lifecycle"]
    life_fields = {"coordinator_calls", "reset_calls", "skill_writes",
                   "revision_replays", "submitted"}
    need(type(lifecycle) is dict and set(lifecycle) == life_fields,
         "invalid lifecycle accounting")
    for key in life_fields - {"submitted"}:
        need(type(lifecycle[key]) is int and lifecycle[key] >= 0,
             f"invalid lifecycle count: {key}")
    need(type(lifecycle["submitted"]) is bool, "invalid submitted flag")
    if phase == "exam":
        for key in ("coordinator_calls", "reset_calls", "skill_writes", "revision_replays"):
            need(lifecycle[key] == 0, f"exam used forbidden lifecycle operation: {key}")
    validate_skill_audit(trace["skill_audit"])
    validate_usage(trace["model_usage"])
    need(trace["declaration"] in ("done", "give_up"), "invalid declaration")
    check = trace["independent_check"]
    need(type(check) is dict and type(check.get("passed")) is bool,
         "missing independent Check")
    need(trace["autonomous_success"] is
         (trace["declaration"] == "done" and check["passed"]),
         "autonomous success rule drift")
    return True


def plan():
    return {
        "protocol": PROTOCOL,
        "official_compatibility": False,
        "service_start_policy": SERVICE_START_POLICY,
        "required_dirs": list(REQUIRED_DIRS),
        "required_files": list(REQUIRED_FILES),
        "observation_keys": list(OBSERVATION_KEYS),
        "phases": {
            "playground": {"ops": list(PLAYGROUND_OPS), "replay_on_revision": True,
                           "coordinator": True, "skill_write": "host_after_submit"},
            "exam": {"ops": list(EXAM_OPS), "replay_on_revision": False,
                     "coordinator": False, "skill_write": False},
        },
        "usage_methods": {source: list(methods) for source, methods in USAGE_METHODS.items()},
        "result_rule": "autonomous_success = declaration == done AND independent_check.passed",
        "physical_trials": 0,
        "model_scores": 0,
    }


def self_test():
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as name:
        root = Path(name)
        for relative in REQUIRED_DIRS:
            (root / relative).mkdir()
        (root / "policy.py").write_text("class Policy(BasePolicy):\n    pass\n", encoding="utf-8")
        (root / "ports.json").write_text('{"sam3":8114,"contact_graspnet":8115}', encoding="utf-8")
        for relative in ("prompts/main-agent-prompt.md", "prompts/subagent-prompt.md"):
            (root / relative).write_text("read-only prompt\n", encoding="utf-8")
        (root / "upstream/REVISION").write_text("fa00f0e\n", encoding="utf-8")
        manifest = build_manifest(
            root, upstream_revision="fa00f0e", adapter_revision="fb72245",
            requested_keys=("exam/instruction", "view/front/rgb"),
            available_keys=("exam/instruction",),
        )
        validate_manifest(manifest)

    skills = FrozenSkills({"grasp-v1": "Check the view before grasp."})
    skills.freeze()
    skills.read("grasp-v1", phase="exam", frame=2)
    usage = {"by_source": {
        "gateway": [{"call_id": "gateway:1", "method": "api.model.coding",
                      "source": "gateway", "prompt_sha256": "a" * 64,
                      "response_sha256": "b" * 64, "tokens": 10, "latency_ms": 2.5}],
        "policy": [{"call_id": "policy:1", "method": "api.model.request",
                    "source": "policy", "prompt_sha256": "c" * 64,
                    "response_sha256": "d" * 64, "tokens": 4, "latency_ms": 1.25}],
    }}
    trace = {
        "protocol": PROTOCOL,
        "phase": "exam",
        "events": [{"op": "append"}, {"op": "done"}],
        "lifecycle": {"coordinator_calls": 0, "reset_calls": 0, "skill_writes": 0,
                       "revision_replays": 0, "submitted": True},
        "skill_audit": skills.audit(),
        "model_usage": usage,
        "declaration": "done",
        "independent_check": {"passed": True},
        "autonomous_success": True,
    }
    validate_operation({"op": "append", "segment": "x", "actions": [
        {"kind": "look", "target": "front", "steps": 1}]}, "exam")
    validate_trace(trace)
    return {"protocol": PROTOCOL, "status": "passed", "manifest_verified": True,
            "trace_verified": True, "official_compatibility": False,
            "physical_trials": 0, "model_scores": 0}


if __name__ == "__main__":
    print(json.dumps(self_test(), indent=2, sort_keys=True))
