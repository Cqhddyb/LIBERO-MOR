"""ASPIRE interoperability and RUA pilot receipt boundary.

This module reuses the public RoboRSIBench ASPIRE policy boundary without
starting its services or importing its runtime. It emits the documented
``plan/run/inspect`` command shape, validates a trusted host trace, and turns
one non-sealed Exam trial into a separate RUA diagnostic card.

The official RoboRSIBench task score is never used as a VLA-Diag score. A
physical pilot is admitted only when the ASPIRE package gate, external IPC
gate, manual service-health evidence, independent host Check, and replay
digest are all present.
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
if str(EXTERNAL) not in sys.path:
    sys.path.insert(0, str(EXTERNAL))
import aspire_external as external


PROTOCOL = "vla-diag-rua-aspire-interop-v1"
PILOT_PROTOCOL = "vla-diag-rua-aspire-pilot-v1"
CLI = "roborsibench"
RUN_PROTOCOLS = ("direct", "transfer")
REQUIRED_SERVICES = tuple(external.REQUIRED_SERVICES)
IDENTIFIER = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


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


def _identifier(value, name):
    need(type(value) is str and IDENTIFIER.fullmatch(value) is not None, name)
    return value


def _path_text(value, name):
    need(type(value) is str and value and "\x00" not in value, name)
    return value


def contract():
    """Return the stable interop contract used by the runner and tests."""
    return {
        "protocol": PROTOCOL,
        "pilot_protocol": PILOT_PROTOCOL,
        "official_cli": CLI,
        "run_protocols": list(RUN_PROTOCOLS),
        "required_services": list(REQUIRED_SERVICES),
        "service_start_policy": external.SERVICE_START_POLICY,
        "policy_boundary": {
            "entrypoint": "policy.py",
            "base_class": "Policy(BasePolicy)",
            "upstream_revision": external.ASPIRE_UPSTREAM_REVISION,
            "playground": ["append", "revise", "repeat", "done", "give_up",
                           "reset", "submit", "finish"],
            "exam": ["append", "done", "give_up"],
            "observations_are_host_authorized": True,
            "model_usage_sources": ["gateway", "policy"],
        },
        "score_boundary": {
            "official_aspire_score_claimed": False,
            "native_vla_leaderboard": False,
            "package_gate_trials": 0,
            "interop_contract_trials": 0,
            "pilot_trial_unit": "one trusted Exam seed",
        },
        "admission_requirements": [
            "package_manifest_verified",
            "external_ipc_receipt_passed",
            "manual_service_health_receipt_passed",
            "non_sealed_task",
            "Exam_trace_and_agent_declaration",
            "independent_host_check",
            "strict_replay_digest",
        ],
    }


def build_run_plan(policy_root, *, scene, target, output_root,
                   runtime_launcher, protocol="direct"):
    """Build the documented RoboRSIBench command plan without executing it."""
    root = Path(policy_root).resolve(strict=True)
    need(root.is_dir(), "policy root is not a directory")
    scene = _identifier(scene, "invalid scene")
    target = _identifier(target, "invalid target")
    need(protocol in RUN_PROTOCOLS, "invalid RoboRSIBench protocol")
    launcher = _path_text(str(runtime_launcher), "invalid runtime launcher")
    output = Path(output_root).absolute()
    need(root not in output.parents, "output root must be outside policy root")
    run_output = output / protocol / scene
    plan_command = [CLI, "plan", "--protocol", protocol, "--scene", scene,
                    "--target", target]
    run_command = [CLI, "run", "--protocol", protocol, "--scene", scene,
                   "--target", target, "--policy", str(root),
                   "--runtime-launcher", launcher, "--output", str(output)]
    inspect_command = [CLI, "inspect", str(run_output)]
    body = {
        "protocol": PROTOCOL,
        "official_cli": CLI,
        "policy_entrypoint": "policy.py",
        "run_protocol": protocol,
        "scene": scene,
        "target": target,
        "policy_root": str(root),
        "runtime_launcher": launcher,
        "output_root": str(output),
        "run_output": str(run_output),
        "service_start_policy": external.SERVICE_START_POLICY,
        "commands": {
            "plan": plan_command,
            "run": run_command,
            "inspect": inspect_command,
        },
        "score_boundary": {
            "official_aspire_score_claimed": False,
            "native_vla_leaderboard": False,
            "physical_trials": 0,
            "model_scores": 0,
        },
    }
    body["plan_sha256"] = digest(body)
    return body


def validate_run_plan(plan):
    fields = {
        "protocol", "official_cli", "policy_entrypoint", "run_protocol",
        "scene", "target", "policy_root", "runtime_launcher", "output_root",
        "run_output", "service_start_policy", "commands", "score_boundary",
        "plan_sha256",
    }
    need(type(plan) is dict and set(plan) == fields, "invalid ASPIRE run plan")
    body = dict(plan)
    recorded = body.pop("plan_sha256")
    need(recorded == digest(body), "run plan digest drift")
    need(plan["protocol"] == PROTOCOL and plan["official_cli"] == CLI,
         "run plan protocol drift")
    need(plan["policy_entrypoint"] == "policy.py", "policy entrypoint drift")
    need(plan["run_protocol"] in RUN_PROTOCOLS, "run protocol drift")
    _identifier(plan["scene"], "invalid scene")
    _identifier(plan["target"], "invalid target")
    _path_text(plan["policy_root"], "invalid policy root")
    _path_text(plan["runtime_launcher"], "invalid runtime launcher")
    _path_text(plan["output_root"], "invalid output root")
    _path_text(plan["run_output"], "invalid run output")
    need(plan["service_start_policy"] == external.SERVICE_START_POLICY,
         "service start policy drift")
    commands = plan["commands"]
    need(type(commands) is dict and set(commands) == {"plan", "run", "inspect"},
         "invalid command set")
    for key in commands:
        need(type(commands[key]) is list and all(type(arg) is str and arg for arg in commands[key]),
             f"invalid {key} command")
    need(commands["plan"][:2] == [CLI, "plan"], "plan command drift")
    need(commands["run"][:2] == [CLI, "run"], "run command drift")
    need(commands["inspect"][:2] == [CLI, "inspect"], "inspect command drift")
    boundary = plan["score_boundary"]
    need(boundary == {
        "official_aspire_score_claimed": False,
        "native_vla_leaderboard": False,
        "physical_trials": 0,
        "model_scores": 0,
    }, "run plan score boundary drift")
    return True


def _validate_service_health(health, manifest=None):
    fields = {"passed", "services"}
    need(type(health) is dict and set(health) == fields,
         "invalid service health receipt")
    services = health["services"]
    need(type(services) is dict and set(services) == set(REQUIRED_SERVICES),
         "service health set drift")
    declared_ports = (
        manifest["surface_manifest"]["services"] if manifest is not None else None
    )
    all_passed = True
    for name in REQUIRED_SERVICES:
        row = services[name]
        need(type(row) is dict and set(row) == {"port", "healthy", "evidence_sha256"},
             f"invalid health row: {name}")
        need(type(row["port"]) is int and 1 <= row["port"] <= 65535,
             f"invalid health port: {name}")
        if declared_ports is not None:
            need(row["port"] == declared_ports[name], f"health port mismatch: {name}")
        need(type(row["healthy"]) is bool, f"invalid health status: {name}")
        _sha(row["evidence_sha256"], f"invalid health evidence: {name}")
        all_passed = all_passed and row["healthy"]
    need(type(health["passed"]) is bool and health["passed"] is all_passed,
         "service health summary drift")
    need(health["passed"], "manual ASPIRE service health did not pass")
    return True


def _validate_ipc(ipc):
    fields = {"protocol", "passed", "receipt_sha256"}
    need(type(ipc) is dict and set(ipc) == fields, "invalid external IPC receipt")
    need(type(ipc["protocol"]) is str and ipc["protocol"], "invalid IPC protocol")
    need(ipc["passed"] is True, "external IPC gate did not pass")
    _sha(ipc["receipt_sha256"], "invalid IPC receipt digest")
    return True


def _validate_task(task):
    fields = {"suite", "task_id", "seed", "sealed_holdout_touched"}
    need(type(task) is dict and set(task) == fields, "invalid RUA task identity")
    need(type(task["suite"]) is str and task["suite"], "invalid task suite")
    need(type(task["task_id"]) is int and not isinstance(task["task_id"], bool)
         and task["task_id"] >= 0, "invalid task id")
    need(type(task["seed"]) is int and not isinstance(task["seed"], bool)
         and task["seed"] >= 0, "invalid task seed")
    need(task["sealed_holdout_touched"] is False, "sealed holdout was touched")
    if task["suite"] == "libero_object":
        need(task["task_id"] not in {7, 8, 9}, "sealed libero_object task")
    return True


def _validate_physical(physical):
    fields = {
        "strict", "strict20_defined", "strict20", "relaxed", "other_run3",
        "intervention_delivered", "recovered", "strict_after_recovery",
        "replay_sha256",
    }
    need(type(physical) is dict and set(physical) == fields,
         "invalid physical pilot evidence")
    for key in fields - {"replay_sha256"}:
        need(type(physical[key]) is bool, f"invalid physical flag: {key}")
    _sha(physical["replay_sha256"], "invalid replay digest")
    need(not physical["strict20"] or physical["strict20_defined"],
         "strict20 result without a defined denominator")
    need(not physical["strict20"] or physical["strict"],
         "strict20 cannot pass when strict fails")
    if not physical["intervention_delivered"]:
        need(not physical["recovered"] and not physical["strict_after_recovery"],
             "recovery claimed without an intervention")
    return True


def build_pilot_receipt(*, manifest, run_plan, trace, task, ipc,
                        service_health, physical):
    """Admit one trusted Exam run as a separate RUA pilot receipt."""
    external.validate_manifest(manifest)
    validate_run_plan(run_plan)
    external.validate_trace(trace, manifest=manifest)
    need(trace["phase"] == "exam", "physical pilot must use Exam phase")
    _validate_task(task)
    _validate_ipc(ipc)
    _validate_service_health(service_health, manifest)
    _validate_physical(physical)
    need(physical["strict"] is trace["independent_check"]["passed"],
         "physical strict result disagrees with host Check")
    final_event = trace["events"][-1]
    declaration_source = final_event.get("declaration_source", "agent")
    need(declaration_source == "agent", "pilot declaration is not autonomous")
    usage = external.validate_model_usage(trace["model_usage"])
    body = {
        "protocol": PILOT_PROTOCOL,
        "interop_protocol": PROTOCOL,
        "manifest_sha256": manifest["manifest_sha256"],
        "run_plan_sha256": run_plan["plan_sha256"],
        "trace_sha256": digest(trace),
        "task": task,
        "phase": "exam",
        "declaration": trace["declaration"],
        "declaration_source": declaration_source,
        "independent_check_passed": trace["independent_check"]["passed"],
        "autonomous_success": trace["autonomous_success"],
        "physical": physical,
        "timing": trace["timing"],
        "model_usage": trace["model_usage"],
        "model_usage_totals": usage,
        "service_health": service_health,
        "external_ipc": ipc,
        "score_boundary": {
            "official_aspire_score_claimed": False,
            "native_vla_leaderboard": False,
            "physical_trials": 1,
            "model_scores": 1,
        },
    }
    body["receipt_sha256"] = digest(body)
    return body


def validate_pilot_receipt(receipt, *, manifest=None, run_plan=None):
    fields = {
        "protocol", "interop_protocol", "manifest_sha256", "run_plan_sha256",
        "trace_sha256", "task", "phase", "declaration", "declaration_source",
        "independent_check_passed", "autonomous_success", "physical", "timing",
        "model_usage", "model_usage_totals", "service_health", "external_ipc",
        "score_boundary", "receipt_sha256",
    }
    need(type(receipt) is dict and set(receipt) == fields, "invalid pilot receipt")
    body = dict(receipt)
    recorded = body.pop("receipt_sha256")
    need(recorded == digest(body), "pilot receipt digest drift")
    need(receipt["protocol"] == PILOT_PROTOCOL and
         receipt["interop_protocol"] == PROTOCOL, "pilot protocol drift")
    need(receipt["phase"] == "exam", "pilot phase drift")
    _sha(receipt["manifest_sha256"], "invalid manifest digest")
    _sha(receipt["run_plan_sha256"], "invalid run plan digest")
    _sha(receipt["trace_sha256"], "invalid trace digest")
    _validate_task(receipt["task"])
    need(receipt["declaration"] in ("done", "give_up"), "invalid declaration")
    need(receipt["declaration_source"] == "agent", "non-agent declaration")
    need(type(receipt["independent_check_passed"]) is bool and
         type(receipt["autonomous_success"]) is bool, "invalid check summary")
    need(receipt["autonomous_success"] is
         (receipt["declaration"] == "done" and receipt["independent_check_passed"]),
         "autonomous success rule drift")
    _validate_physical(receipt["physical"])
    need(receipt["physical"]["strict"] is receipt["independent_check_passed"],
         "pilot strict/check mismatch")
    timing = receipt["timing"]
    need(type(timing) is dict and set(timing) == {
        "wall_ms", "simulation_steps", "inference_wait_ms"}, "invalid pilot timing")
    for key, value in timing.items():
        need(type(value) in (int, float) and not isinstance(value, bool) and value >= 0,
             f"invalid pilot timing field: {key}")
    totals = external.validate_model_usage(receipt["model_usage"])
    need(totals == receipt["model_usage_totals"], "model usage totals drift")
    _validate_ipc(receipt["external_ipc"])
    if manifest is not None:
        external.validate_manifest(manifest)
        need(receipt["manifest_sha256"] == manifest["manifest_sha256"],
             "pilot manifest mismatch")
        _validate_service_health(receipt["service_health"], manifest)
    else:
        _validate_service_health(receipt["service_health"])
    if run_plan is not None:
        validate_run_plan(run_plan)
        need(receipt["run_plan_sha256"] == run_plan["plan_sha256"],
             "pilot run plan mismatch")
    need(receipt["score_boundary"] == {
        "official_aspire_score_claimed": False,
        "native_vla_leaderboard": False,
        "physical_trials": 1,
        "model_scores": 1,
    }, "pilot score boundary drift")
    return True


def _ratio(n, d):
    need(type(n) is int and type(d) is int and 0 <= n <= d, "invalid ratio")
    return {"n": n, "d": d, "rate": n / d if d else None}


def build_diagnostic_card(receipt):
    """Build one separate RUA card from a verified pilot receipt."""
    validate_pilot_receipt(receipt)
    physical = receipt["physical"]
    timing = receipt["timing"]
    intervention_den = int(physical["intervention_delivered"])
    recovered = int(physical["recovered"])
    strict_after_recovery = int(physical["strict_after_recovery"])
    card = {
        "protocol": "vla-diag-rua-diagnostic-card-v1",
        "source_receipt_sha256": receipt["receipt_sha256"],
        "scope": "RUA-ASPIRE external policy pilot",
        "not_native_vla": True,
        "official_aspire_score_claimed": False,
        "task": receipt["task"],
        "declaration": receipt["declaration"],
        "autonomous_success": receipt["autonomous_success"],
        "physical": {
            "strict": _ratio(int(physical["strict"]), 1),
            "strict20": _ratio(int(physical["strict20"]),
                                int(physical["strict20_defined"])),
            "strict20_defined": physical["strict20_defined"],
            "relaxed": _ratio(int(physical["relaxed"]), 1),
            "other_run3": _ratio(int(physical["other_run3"]), 1),
        },
        "intervention_recovery": {
            "delivered": _ratio(intervention_den, 1),
            "recovered": _ratio(recovered, intervention_den),
            "strict_after_recovery": _ratio(strict_after_recovery, intervention_den),
        },
        "pace": {
            "wall_ms": timing["wall_ms"],
            "simulation_steps": timing["simulation_steps"],
            "inference_wait_ms": timing["inference_wait_ms"],
            "inference_wait_fraction": (
                timing["inference_wait_ms"] / timing["wall_ms"]
                if timing["wall_ms"] else None
            ),
        },
        "model_usage": receipt["model_usage_totals"],
        "services": receipt["service_health"],
        "score_boundary": receipt["score_boundary"],
    }
    card["card_sha256"] = digest(card)
    return card


def _load(path):
    raw = Path(path).read_bytes().replace(b"\r\n", b"\n")
    value = json.loads(raw)
    return value, raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--contract", action="store_true")
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--verify-pilot", type=Path)
    mode.add_argument("--card", type=Path)
    parser.add_argument("--policy", type=Path)
    parser.add_argument("--scene")
    parser.add_argument("--target")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--runtime-launcher")
    parser.add_argument("--protocol", default="direct")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--run-plan", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.contract:
        print(json.dumps(contract(), indent=2, sort_keys=True))
        return
    if args.plan:
        for value, name in ((args.policy, "--policy"), (args.scene, "--scene"),
                            (args.target, "--target"), (args.output, "--output"),
                            (args.runtime_launcher, "--runtime-launcher")):
            if value is None:
                parser.error(f"--plan requires {name}")
        plan = build_run_plan(args.policy, scene=args.scene, target=args.target,
                              output_root=args.output,
                              runtime_launcher=args.runtime_launcher,
                              protocol=args.protocol)
        validate_run_plan(plan)
        payload = encode(plan) + b"\n"
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_bytes(payload)
        else:
            print(json.dumps(plan, indent=2, sort_keys=True))
        return
    if args.verify_pilot:
        receipt, raw = _load(args.verify_pilot)
        manifest = _load(args.manifest)[0] if args.manifest else None
        run_plan = _load(args.run_plan)[0] if args.run_plan else None
        validate_pilot_receipt(receipt, manifest=manifest, run_plan=run_plan)
        need(encode(receipt) + b"\n" == raw, "pilot receipt bytes changed")
        print(json.dumps({"status": "passed", "receipt_sha256": digest(raw),
                          "physical_trials": 1, "model_scores": 1,
                          "native_vla_leaderboard": False}, sort_keys=True))
        return
    receipt, raw = _load(args.card)
    validate_pilot_receipt(receipt)
    card = build_diagnostic_card(receipt)
    payload = encode(card) + b"\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(payload)
    else:
        print(json.dumps(card, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
