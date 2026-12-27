"""AT11: ingest an external RoboRSIBench ASPIRE policy into VLA-Diag.

This module validates the public ASPIRE policy-tree boundary and the host
receipt that a real worker must produce. It does not import the external
runtime, start third-party services, execute policy code, or create a physical
trial. A physical worker is admitted only after this package/trace contract and
the separate IPC gate pass.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
ATLAS = HERE.parent / "codex-031-atlas"
if str(ATLAS) not in sys.path:
    sys.path.insert(0, str(ATLAS))
import aspire_surface as surface


PROTOCOL = "vla-diag-rua-aspire-external-v1"
ASPIRE_UPSTREAM_REVISION = "fa00f0ef2bc1d91d594b9aa502c22133c9f538f7"
REQUIRED_SERVICES = ("contact_graspnet", "sam3")
SERVICE_START_POLICY = "manual_external_host_only"
OBSERVATION_KEYS = tuple(surface.OBSERVATION_KEYS)
PHASES = ("playground", "exam")
OPS = (
    "read",
    "plan_ee",
    "plan_motion",
    "navigation.map",
    "robot.get_state",
    "robot.move_joints",
    "action",
    "policy.record",
    "request.status",
    "done",
    "give_up",
    "reset",
    "submit",
    "finish",
)
EXAM_FORBIDDEN_OPS = {"reset", "submit", "finish"}
USAGE_SOURCES = ("gateway", "policy")
USAGE_METHODS = {
    "gateway": ("api.model.call", "api.model.open", "api.model.coding",
                "api.model.responses"),
    "policy": ("api.model.request", "api.model.begin", "api.model.report"),
}
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}\Z")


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
    need(type(value) is str and HEX64.fullmatch(value) is not None, name)
    return value


def _list_of_strings(value, name, *, nonempty=True):
    need(type(value) is list and (bool(value) or not nonempty), name)
    need(all(type(item) is str for item in value), name)
    need(len(value) == len(set(value)), name)
    return value


def _frame(value):
    need(type(value) is int and not isinstance(value, bool) and value >= 0,
         "invalid frame")
    return value


def host_contract():
    """Return the no-score host contract used by the external adapter."""
    return {
        "protocol": PROTOCOL,
        "policy_entrypoint": "policy.py",
        "upstream_revision": ASPIRE_UPSTREAM_REVISION,
        "service_start_policy": SERVICE_START_POLICY,
        "observation_keys": list(OBSERVATION_KEYS),
        "permission_rule": "read batches are atomic; any unauthorized key rejects the whole read",
        "phases": {
            "playground": {
                "tools": ["action", "navigation.map", "done", "give_up", "reset", "finish"],
                "retries": True,
                "skill_write": "host_after_submit",
            },
            "exam": {
                "tools": ["action", "navigation.map", "done", "give_up"],
                "retries": False,
                "skill_write": False,
            },
        },
        "api_mapping": {
            "api.read": "authorized VLA-Diag frame snapshot",
            "api.robot.plan_ee": "host planner; plan receipt only",
            "api.robot.plan_motion": "host planner; plan receipt only",
            "api.navigation.map": "authorized navigation snapshot; no hidden map state",
            "api.robot.get_state": "authorized robot/action-group snapshot",
            "api.robot.move_joints": "bounded joint target routed through host action receipt",
            "api.action": "bounded host action with actual execution receipt",
            "api.policy.record": "audit-only program/verification evidence; no score effect",
            "api.request.status": "host receipt query; no action replay",
            "api.done/api.give_up": "declaration; independent Check decides success",
            "api.reset": "Playground-only retry and fresh current-scene receipt",
            "api.submit": "Playground-only session close after settled attempt",
            "api.model.call": "metered independent gateway call",
            "api.model.open/api.model.coding": "metered persistent coding session",
            "api.model.responses": "metered Responses request",
            "api.model.request/attempt": "metered external-service logical request",
        },
        "score_boundary": {
            "native_vla_leaderboard": False,
            "physical_trials": 0,
            "model_scores": 0,
            "success_rule": "declaration == done AND independent_check.passed",
        },
    }


def build_manifest(policy_root, *, adapter_revision, requested_keys,
                   available_keys=None, policy_id=None):
    """Build a path-independent manifest for an official-format ASPIRE tree."""
    root = Path(policy_root).resolve(strict=True)
    requested_keys = list(requested_keys)
    if available_keys is None:
        available_keys = requested_keys
    available_keys = list(available_keys)
    core = surface.build_manifest(
        root,
        upstream_revision=ASPIRE_UPSTREAM_REVISION,
        adapter_revision=adapter_revision,
        requested_keys=requested_keys,
        available_keys=available_keys,
        policy_id=policy_id,
    )
    services = core["services"]
    need(set(REQUIRED_SERVICES) <= set(services),
         "ASPIRE policy tree is missing required external services")
    body = {
        "protocol": PROTOCOL,
        "policy_format": "RoboRSIBench-ASPIRE",
        "official_policy_format": True,
        "official_score_claimed": False,
        "service_start_policy": SERVICE_START_POLICY,
        "required_services": list(REQUIRED_SERVICES),
        "upstream_revision": ASPIRE_UPSTREAM_REVISION,
        "adapter_revision": adapter_revision,
        "policy_id": core["policy_id"],
        "surface_manifest": core,
        "host_contract": host_contract(),
    }
    body["manifest_sha256"] = digest(body)
    return body


def validate_manifest(manifest):
    need(type(manifest) is dict and manifest.get("protocol") == PROTOCOL,
         "wrong ASPIRE external manifest protocol")
    recorded = manifest.get("manifest_sha256")
    body = dict(manifest)
    body.pop("manifest_sha256", None)
    need(recorded == digest(body), "manifest digest drift")
    need(manifest.get("official_policy_format") is True and
         manifest.get("official_score_claimed") is False,
         "official-format score boundary drift")
    need(manifest.get("service_start_policy") == SERVICE_START_POLICY,
         "service start policy drift")
    need(manifest.get("upstream_revision") == ASPIRE_UPSTREAM_REVISION,
         "ASPIRE upstream revision drift")
    need(manifest.get("required_services") == list(REQUIRED_SERVICES),
         "required service order drift")
    surface_manifest = manifest.get("surface_manifest")
    surface.validate_manifest(surface_manifest)
    need(surface_manifest.get("upstream_revision") == ASPIRE_UPSTREAM_REVISION,
         "surface upstream revision drift")
    services = surface_manifest.get("services", {})
    need(set(REQUIRED_SERVICES) <= set(services), "required service missing")
    need(manifest.get("host_contract") == host_contract(), "host contract drift")
    return True


def authorize_read(requested_keys, available_keys):
    """Apply ASPIRE's atomic policy_available_keys read rule."""
    requested = _list_of_strings(list(requested_keys), "invalid requested keys")
    available = _list_of_strings(list(available_keys), "invalid available keys")
    need(set(available) <= set(OBSERVATION_KEYS), "available key is not host-authorized")
    need(set(requested) <= set(OBSERVATION_KEYS), "requested key is not host-known")
    denied = [key for key in requested if key not in set(available)]
    if denied:
        return {"ok": False, "code": "PERMISSION_DENIED", "denied_keys": denied,
                "delivered_keys": []}
    return {"ok": True, "code": "OK", "denied_keys": [],
            "delivered_keys": requested}


def _common_event(event, phase):
    need(type(event) is dict and type(event.get("op")) is str, "invalid host event")
    op = event["op"]
    need(op in OPS, f"unsupported host event: {op}")
    need(phase in PHASES, "invalid event phase")
    if op in EXAM_FORBIDDEN_OPS and phase == "exam":
        raise ValueError(f"{op} is forbidden in exam")
    if op not in ("done", "give_up", "reset", "submit", "finish"):
        _frame(event.get("frame"))
    return op


def _validate_optional_declaration_fields(event, *, allow_seed=True,
                                          allow_generation=False,
                                          allow_status=False):
    """Validate optional ASPIRE declaration parameters without hiding them."""
    allowed = {"op", "reason", "declaration_source"}
    if allow_seed:
        allowed.update({"seed_mode", "include_settled_attempt"})
    if allow_generation:
        allowed.add("generation")
    if allow_status:
        allowed.add("status")
    need(set(event) <= allowed, "invalid declaration fields")
    if "seed_mode" in event:
        need(event["seed_mode"] in ("same", "random"), "invalid seed mode")
    if "include_settled_attempt" in event:
        need(type(event["include_settled_attempt"]) is bool,
             "invalid settled-attempt flag")
    if "generation" in event:
        need(type(event["generation"]) is int and event["generation"] >= 0,
             "invalid generation")
    if "status" in event:
        need(event["status"] in (None, "done", "give_up"),
             "invalid submission status")
    if "reason" in event:
        need(event["reason"] is None or
             (type(event["reason"]) is str and event["reason"]),
             "invalid declaration reason")
    if "declaration_source" in event:
        need(event["declaration_source"] in ("agent", "adapter"),
             "invalid declaration source")


def _validate_action_receipt(event):
    expected = {"op", "frame", "requested_steps", "admitted_steps",
                "executed_steps", "charged_steps", "budget_before",
                "budget_after", "status", "observation_ref"}
    need(set(event) == expected, "invalid action event fields")
    _frame(event["frame"])
    for key in ("requested_steps", "admitted_steps", "executed_steps",
                "charged_steps", "budget_before", "budget_after"):
        need(type(event[key]) is int and not isinstance(event[key], bool)
             and event[key] >= 0, f"invalid action count: {key}")
    need(event["admitted_steps"] <= event["requested_steps"] and
         event["executed_steps"] <= event["admitted_steps"] and
         event["charged_steps"] == event["executed_steps"] and
         event["budget_after"] == event["budget_before"] - event["charged_steps"],
         "action budget arithmetic drift")
    need(event["status"] in ("executed", "partially_executed", "not_executed"),
         "invalid action status")
    need(event["observation_ref"] is None or
         (type(event["observation_ref"]) is str and event["observation_ref"]),
         "invalid action reference")


def validate_event(event, *, phase, available_keys):
    """Validate one normalized receipt event from a real ASPIRE worker."""
    op = _common_event(event, phase)
    if op == "read":
        expected = {"op", "frame", "requested_keys", "delivered_keys",
                    "denied_keys", "observation_ref"}
        need(set(event) == expected, "invalid read event fields")
        _frame(event["frame"])
        requested = _list_of_strings(event["requested_keys"], "read request")
        auth = authorize_read(requested, list(available_keys))
        need(event["denied_keys"] == auth["denied_keys"] and
             event["delivered_keys"] == auth["delivered_keys"],
             "read permission receipt drift")
        need(event["observation_ref"] is None or
             (type(event["observation_ref"]) is str and event["observation_ref"]),
             "invalid observation reference")
    elif op in ("plan_ee", "plan_motion"):
        expected = {"op", "frame", "planner", "status", "observation_ref"}
        need(set(event) == expected, "invalid planning event fields")
        _frame(event["frame"])
        need(type(event["planner"]) is str and event["planner"], "invalid planner")
        need(event["status"] in ("planned", "failed"), "invalid planner status")
        need(event["observation_ref"] is None or
             (type(event["observation_ref"]) is str and event["observation_ref"]),
             "invalid planning reference")
    elif op in ("action", "robot.move_joints"):
        _validate_action_receipt(event)
    elif op in ("navigation.map", "robot.get_state"):
        expected = {"op", "frame", "status", "observation_ref"}
        need(set(event) == expected, "invalid snapshot event fields")
        _frame(event["frame"])
        need(event["status"] in ("returned", "failed"),
             "invalid snapshot status")
        need(event["observation_ref"] is None or
             (type(event["observation_ref"]) is str and event["observation_ref"]),
             "invalid snapshot reference")
    elif op == "policy.record":
        expected = {"op", "frame", "kind", "status"}
        need(set(event) == expected, "invalid policy record event fields")
        _frame(event["frame"])
        need(event["kind"] in ("program", "verification"),
             "invalid policy record kind")
        need(event["status"] in ("recorded", "failed"),
             "invalid policy record status")
    elif op == "request.status":
        expected = {"op", "frame", "request_id", "status",
                    "execution_state", "executed_steps"}
        need(set(event) == expected, "invalid request status event fields")
        _frame(event["frame"])
        need(type(event["request_id"]) is str and event["request_id"],
             "invalid request id")
        need(event["status"] in ("pending", "completed", "expired", "unknown"),
             "invalid request status")
        need(event["execution_state"] in (
            "executed", "partially_executed", "not_executed", "unknown", None),
             "invalid execution state")
        need(event["executed_steps"] is None or
             (type(event["executed_steps"]) is int and event["executed_steps"] >= 0),
             "invalid confirmed steps")
    elif op in ("done", "give_up"):
        _validate_optional_declaration_fields(event)
    elif op == "reset":
        _validate_optional_declaration_fields(event, allow_generation=True)
    else:
        _validate_optional_declaration_fields(
            event, allow_seed=False, allow_generation=True, allow_status=True)
    return True


def validate_model_usage(usage):
    need(type(usage) is dict and set(usage) == {"by_source"}, "invalid model ledger")
    by_source = usage["by_source"]
    need(type(by_source) is dict and set(by_source) == set(USAGE_SOURCES),
         "model ledger sources")
    seen = set()
    totals = {source: {"calls": 0, "tokens": 0, "latency_ms": 0.0}
              for source in USAGE_SOURCES}
    for source in USAGE_SOURCES:
        rows = by_source[source]
        need(type(rows) is list, "model ledger rows")
        for row in rows:
            need(type(row) is dict and set(row) == {
                "call_id", "method", "source", "prompt_sha256",
                "response_sha256", "tokens", "latency_ms"},
                 "invalid model ledger row")
            need(row["source"] == source and type(row["call_id"]) is str and
                 ID.fullmatch(row["call_id"]) is not None and
                 row["call_id"] not in seen, "duplicate model call id")
            need(row["method"] in USAGE_METHODS[source], "method/source mismatch")
            _sha(row["prompt_sha256"], "invalid prompt digest")
            _sha(row["response_sha256"], "invalid response digest")
            need(type(row["tokens"]) is int and not isinstance(row["tokens"], bool)
                 and row["tokens"] >= 0, "invalid token count")
            need(type(row["latency_ms"]) in (int, float)
                 and not isinstance(row["latency_ms"], bool)
                 and row["latency_ms"] >= 0, "invalid latency")
            seen.add(row["call_id"])
            totals[source]["calls"] += 1
            totals[source]["tokens"] += row["tokens"]
            totals[source]["latency_ms"] += float(row["latency_ms"])
    return {"calls": len(seen), "by_source": totals}


def validate_trace(trace, *, manifest):
    fields = {"protocol", "manifest_sha256", "phase", "seed", "available_keys",
              "events", "declaration", "independent_check", "autonomous_success",
              "model_usage", "timing", "physical_trials", "model_scores",
              "official_score_claimed"}
    need(type(trace) is dict and set(trace) == fields and
         trace["protocol"] == PROTOCOL, "invalid ASPIRE trace")
    validate_manifest(manifest)
    need(trace["manifest_sha256"] == manifest["manifest_sha256"], "manifest mismatch")
    phase = trace["phase"]
    need(phase in PHASES, "invalid trace phase")
    need(type(trace["seed"]) is int and trace["seed"] >= 0, "invalid seed")
    available = _list_of_strings(trace["available_keys"], "trace available keys")
    need(set(available) <= set(OBSERVATION_KEYS), "trace key outside host namespace")
    need(type(trace["events"]) is list and trace["events"], "empty trace")
    remaining = None
    for event in trace["events"]:
        validate_event(event, phase=phase, available_keys=available)
        if event["op"] in ("action", "robot.move_joints"):
            need(remaining is None or event["budget_before"] <= remaining,
                 "action budget increased within a session")
            remaining = event["budget_after"]
    need(trace["declaration"] in ("done", "give_up"), "invalid declaration")
    need(trace["events"][-1].get("op") == trace["declaration"],
         "declaration is not the final event")
    check = trace["independent_check"]
    need(type(check) is dict and type(check.get("passed")) is bool,
         "missing independent Check")
    declaration_source = trace["events"][-1].get("declaration_source", "agent")
    need(trace["autonomous_success"] is
         (trace["declaration"] == "done" and check["passed"] and
          declaration_source == "agent"),
         "autonomous success rule drift")
    validate_model_usage(trace["model_usage"])
    timing = trace["timing"]
    need(type(timing) is dict and set(timing) == {"wall_ms", "simulation_steps",
                                                   "inference_wait_ms"},
         "invalid timing receipt")
    for key in timing:
        need(type(timing[key]) in (int, float) and timing[key] >= 0,
             f"invalid timing field: {key}")
    need(trace["physical_trials"] == 0 and trace["model_scores"] == 0 and
         trace["official_score_claimed"] is False,
         "score boundary drift")
    if phase == "exam":
        need(all(event["op"] not in EXAM_FORBIDDEN_OPS for event in trace["events"]),
             "exam lifecycle drift")
    return True


def synthetic_policy_root(root, *, revision=ASPIRE_UPSTREAM_REVISION):
    """Create only a text fixture for the no-score package gate."""
    root = Path(root)
    for relative in ("upstream", "aspire_runtime", "prompts"):
        (root / relative).mkdir(parents=True, exist_ok=True)
    (root / "policy.py").write_text("class Policy(BasePolicy):\n    pass\n", encoding="utf-8")
    (root / "ports.json").write_text(
        '{"contact_graspnet":8115,"sam3":8114}\n', encoding="utf-8")
    (root / "prompts/main-agent-prompt.md").write_text("main\n", encoding="utf-8")
    (root / "prompts/subagent-prompt.md").write_text("subagent\n", encoding="utf-8")
    (root / "upstream/REVISION").write_text(revision + "\n", encoding="utf-8")
    return root


def self_test():
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as name:
        root = synthetic_policy_root(Path(name) / "policy")
        requested = ["exam/instruction", "exam/frame", "view/front/rgb"]
        manifest = build_manifest(root, adapter_revision="a11e11a",
                                  requested_keys=requested,
                                  available_keys=["exam/instruction", "exam/frame"])
        validate_manifest(manifest)
        denied = authorize_read(requested, manifest["surface_manifest"]["observation"]["policy_available_keys"])
        need(denied["denied_keys"] == ["view/front/rgb"], "permission gate drift")
        usage = {"by_source": {"gateway": [], "policy": []}}
        trace = {
            "protocol": PROTOCOL,
            "manifest_sha256": manifest["manifest_sha256"],
            "phase": "exam",
            "seed": 2234,
            "available_keys": ["exam/instruction", "exam/frame"],
            "events": [
                {"op": "read", "frame": 0,
                 "requested_keys": ["exam/instruction"],
                 "delivered_keys": ["exam/instruction"], "denied_keys": [],
                 "observation_ref": "obs:0"},
                {"op": "action", "frame": 0, "requested_steps": 2,
                 "admitted_steps": 2, "executed_steps": 2, "charged_steps": 2,
                 "budget_before": 200, "budget_after": 198, "status": "executed",
                 "observation_ref": "obs:1"},
                {"op": "done"},
            ],
            "declaration": "done",
            "independent_check": {"passed": True},
            "autonomous_success": True,
            "model_usage": usage,
            "timing": {"wall_ms": 1.0, "simulation_steps": 2,
                       "inference_wait_ms": 0.0},
            "physical_trials": 0,
            "model_scores": 0,
            "official_score_claimed": False,
        }
        validate_trace(trace, manifest=manifest)
        return {"protocol": PROTOCOL, "status": "passed",
                "manifest_verified": True, "trace_verified": True,
                "permission_rule_verified": True, "physical_trials": 0,
                "model_scores": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--self-test", action="store_true")
    mode.add_argument("--manifest", type=Path)
    mode.add_argument("--verify-manifest", type=Path)
    mode.add_argument("--verify-trace", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--adapter-revision", default="a11a11a")
    parser.add_argument("--requested-key", action="append", default=[])
    parser.add_argument("--available-key", action="append")
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--manifest-file", type=Path)
    args = parser.parse_args()
    if args.plan:
        print(json.dumps(host_contract(), indent=2, sort_keys=True))
        return
    if args.self_test:
        print(json.dumps(self_test(), indent=2, sort_keys=True))
        return
    if args.manifest:
        if args.policy is None or args.out is None:
            parser.error("--manifest requires --policy and --out")
        requested = args.requested_key or ["exam/instruction", "exam/frame"]
        available = args.available_key if args.available_key is not None else requested
        result = build_manifest(args.policy, adapter_revision=args.adapter_revision,
                                requested_keys=requested, available_keys=available)
        validate_manifest(result)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(encode(result) + b"\n")
        print(json.dumps({"status": "passed", "manifest_sha256": result["manifest_sha256"],
                          "physical_trials": 0, "model_scores": 0}, sort_keys=True))
        return
    if args.verify_manifest:
        raw = args.verify_manifest.read_bytes().replace(b"\r\n", b"\n")
        manifest = json.loads(raw)
        validate_manifest(manifest)
        need(encode(manifest) + b"\n" == raw, "manifest bytes changed")
        print(digest(raw))
        return
    if args.verify_trace:
        if args.manifest_file is None:
            parser.error("--verify-trace requires --manifest-file")
        trace = json.loads(args.verify_trace.read_bytes())
        manifest = json.loads(args.manifest_file.read_bytes())
        validate_trace(trace, manifest=manifest)
        print(json.dumps({"status": "passed", "physical_trials": 0,
                          "model_scores": 0}, sort_keys=True))
        return


if __name__ == "__main__":
    main()
