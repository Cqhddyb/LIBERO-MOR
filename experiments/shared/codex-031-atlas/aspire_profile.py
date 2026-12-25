"""AT09y: a bounded ASPIRE-inspired lifecycle for Atlas RUA adapters.

This is deliberately not an ASPIRE or RoboRSIBench implementation. It keeps
the useful lifecycle boundary (practice can revise/replay, exam cannot) while
restricting worker output to a small declarative action language. The host
owns execution, observations, budgets, skills and independent checking.
"""
from __future__ import annotations

from hashlib import sha256
import json
import re
from dataclasses import dataclass


PROTOCOL = "atlas-rua-aspire-profile-v1"
PHASES = ("playground", "exam")
PRACTICE_OPS = ("append", "revise", "repeat", "read_skill", "done", "give_up")
EXAM_OPS = ("append", "read_skill", "done", "give_up")
ACTION_KINDS = ("look", "pick", "move", "place", "wait")
TARGETS = ("front", "wrist", "scene", "pudding", "cheese", "plate", "basket")
MAX_ACTIONS = 16
MAX_SEGMENTS = 8
MAX_ATTEMPTS = 8
MAX_STEPS = 560
MAX_TEXT = 4096


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    raw = value if isinstance(value, bytes) else encode(value)
    return sha256(raw).hexdigest()


def need(ok, message):
    if not ok:
        raise ValueError(message)


def plan():
    return {
        "protocol": PROTOCOL,
        "status": "experimental_adapter_contract",
        "not_official": ["ASPIRE", "RoboRSIBench"],
        "phases": {
            "playground": {
                "worker_ops": list(PRACTICE_OPS),
                "replay_on_revision": True,
                "append_execution": "incremental_current_scene",
                "skill_write": "host_only_after_submit",
            },
            "exam": {
                "worker_ops": list(EXAM_OPS),
                "replay_on_revision": False,
                "append_execution": "incremental_current_scene",
                "skill_write": False,
                "one_attempt_per_seed": True,
            },
        },
        "action_language": list(ACTION_KINDS),
        "limits": {
            "max_actions_per_segment": MAX_ACTIONS,
            "max_segments": MAX_SEGMENTS,
            "max_attempts": MAX_ATTEMPTS,
            "max_control_steps": MAX_STEPS,
            "max_text_bytes": MAX_TEXT,
        },
        "worker_never_receives": [
            "simulator_handle",
            "scorer_handle",
            "hidden_labels",
            "mutable_receipts",
            "arbitrary_python_execution",
        ],
        "result_rule": "autonomous_success = declaration == done AND independent_check == pass",
    }


def _text(value, name):
    need(type(value) is str and 0 < len(value.encode()) <= MAX_TEXT, name)
    return value


def validate_action(action):
    need(type(action) is dict and set(action) == {"kind", "target", "steps"}, "invalid action shape")
    need(action["kind"] in ACTION_KINDS, "unknown action kind")
    need(action["target"] in TARGETS, "unknown action target")
    need(type(action["steps"]) is int and not isinstance(action["steps"], bool)
         and 1 <= action["steps"] <= MAX_STEPS, "invalid action steps")
    if action["kind"] == "look":
        need(action["target"] in ("front", "wrist", "scene"), "look target")
    elif action["kind"] == "pick":
        need(action["target"] in ("pudding", "cheese"), "pick target")
    elif action["kind"] == "move":
        need(action["target"] in ("plate", "basket"), "move target")
    elif action["kind"] == "place":
        need(action["target"] in ("plate", "basket"), "place target")
    else:
        need(action["target"] == "scene", "wait target")
    return action


def validate_request(request, phase):
    need(phase in PHASES, "invalid phase")
    need(type(request) is dict and type(request.get("op")) is str, "invalid request")
    allowed = PRACTICE_OPS if phase == "playground" else EXAM_OPS
    op = request["op"]
    need(op in allowed, "operation not allowed in this phase")
    if op in ("append", "revise"):
        need(set(request) == {"op", "segment", "actions"}, "invalid segment request")
        _text(request["segment"], "invalid segment id")
        need(re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", request["segment"]) is not None,
             "invalid segment id")
        need(type(request["actions"]) is list and 0 < len(request["actions"]) <= MAX_ACTIONS,
             "invalid action list")
        for action in request["actions"]:
            validate_action(action)
    elif op == "repeat":
        need(set(request) == {"op"}, "invalid repeat request")
    elif op == "read_skill":
        need(set(request) == {"op", "skill"}, "invalid skill request")
        _text(request["skill"], "invalid skill name")
        need(re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", request["skill"]) is not None,
             "invalid skill name")
    else:
        need(set(request) in ({"op"}, {"op", "reason"}), "invalid declaration request")
        if "reason" in request:
            _text(request["reason"], "invalid declaration reason")
    return request


@dataclass
class FixtureExecutor:
    """Small deterministic executor used only by the contract self-test."""

    goal: str = "basket"
    limit: int = 560

    def __post_init__(self):
        self.charged_steps = 0
        self.reset()

    def reset(self):
        self.state = "start"
        self.carried = None
        self.destination = None
        self.used = 0
        self.events = []
        return self.observe()

    def observe(self):
        return {
            "state": self.state,
            "carried": self.carried,
            "destination": self.destination,
            "used_steps": self.used,
        }

    def run(self, segment, actions):
        steps = sum(action["steps"] for action in actions)
        need(self.charged_steps + steps <= self.limit, "control step budget exhausted")
        for action in actions:
            kind, target = action["kind"], action["target"]
            if kind == "pick" and target == "pudding" and self.state in ("start", "seen"):
                self.carried, self.state = target, "holding"
            elif kind == "look" and target in ("front", "wrist", "scene"):
                if self.state == "start":
                    self.state = "seen"
            elif kind == "move" and target in ("plate", "basket") and self.carried:
                self.destination, self.state = target, "at_destination"
            elif kind == "place" and target == self.destination and self.carried:
                self.carried, self.state = None, "placed"
            elif kind == "wait":
                pass
            else:
                self.state = "fault"
            self.used += action["steps"]
            self.charged_steps += action["steps"]
        result = {
            "segment": segment,
            "observation": self.observe(),
            "error": None if self.state != "fault" else "ACTION_NOT_APPLICABLE",
            "executed_steps": steps,
            "budget_after": {"used": self.charged_steps, "remaining": self.limit - self.charged_steps,
                             "limit": self.limit},
        }
        self.events.append(result)
        return result

    def check(self):
        return {
            "passed": self.state == "placed" and self.destination == self.goal and self.carried is None,
            "state": self.state,
            "destination": self.destination,
            "carried": self.carried,
        }


class Session:
    """Trusted host state machine; never expose this object to a worker."""

    def __init__(self, *, phase, seed, instruction, executor, skills=None,
                 max_attempts=MAX_ATTEMPTS, max_segments=MAX_SEGMENTS):
        need(phase in PHASES, "invalid phase")
        need(type(seed) is int and seed >= 0, "invalid seed")
        _text(instruction, "invalid instruction")
        need(max_attempts > 0 and max_attempts <= MAX_ATTEMPTS, "invalid attempts")
        need(max_segments > 0 and max_segments <= MAX_SEGMENTS, "invalid segments")
        self.phase = phase
        self.seed = seed
        self.instruction = instruction
        self.executor = executor
        self.skills = dict(skills or {})
        for name, text in self.skills.items():
            _text(name, "invalid skill name")
            _text(text, "invalid skill text")
        self.max_attempts = max_attempts
        self.max_segments = max_segments
        self.program = {}
        self.order = []
        self.events = []
        self.skill_reads = []
        self.attempts = 0
        self.declaration = None
        self.closed = False

    def handshake(self):
        return {
            "protocol": PROTOCOL,
            "phase": self.phase,
            "seed": self.seed,
            "instruction": self.instruction,
            "skills": {name: digest(text) for name, text in sorted(self.skills.items())},
            "limits": {"attempts": self.max_attempts, "segments": self.max_segments,
                       "control_steps": self.executor.limit},
        }

    def _response(self, op, *, observation=None, error=None, extra=None):
        response = {
            "protocol": PROTOCOL,
            "phase": self.phase,
            "op": op,
            "request_id": digest([PROTOCOL, self.phase, self.seed, len(self.events), op,
                                   self.last_request_sha256]),
            "request_sha256": self.last_request_sha256,
            "observation": observation,
            "error": error,
            "budget": {"attempts_used": self.attempts, "attempts_remaining": self.max_attempts - self.attempts,
                       "control_steps_used": self.executor.charged_steps,
                       "control_steps_remaining": self.executor.limit - self.executor.charged_steps},
        }
        if extra:
            response.update(extra)
        return response

    def _execute(self, *, replay):
        need(self.attempts < self.max_attempts, "attempt budget exhausted")
        self.attempts += 1
        if replay:
            self.executor.reset()
        result = None
        segments = self.order if replay else self.order[-1:]
        for segment in segments:
            result = self.executor.run(segment, self.program[segment])
        event = {"kind": "execute", "replay": replay, "attempt": self.attempts,
                 "segments": list(segments), "request_sha256": self.last_request_sha256,
                 "result": result}
        self.events.append(event)
        return result

    def request(self, request):
        need(not self.closed, "session already closed")
        validate_request(request, self.phase)
        self.last_request_sha256 = digest(request)
        op = request["op"]
        if op == "append":
            need(request["segment"] not in self.program, "segment already exists")
            need(len(self.order) < self.max_segments, "segment budget exhausted")
            self.program[request["segment"]] = request["actions"]
            self.order.append(request["segment"])
            result = self._execute(replay=False)
            return self._response(op, observation=result["observation"], extra={"execution": result})
        if op == "revise":
            need(request["segment"] in self.program, "unknown segment")
            self.program[request["segment"]] = request["actions"]
            result = self._execute(replay=True)
            return self._response(op, observation=result["observation"], extra={"execution": result})
        if op == "repeat":
            need(self.order, "cannot repeat an empty program")
            result = self._execute(replay=True)
            return self._response(op, observation=result["observation"], extra={"execution": result})
        if op == "read_skill":
            need(request["skill"] in self.skills, "unknown skill")
            text = self.skills[request["skill"]]
            read = {"skill": request["skill"], "sha256": digest(text), "text": text}
            self.skill_reads.append(read)
            self.events.append({"kind": "read_skill", "skill": request["skill"], "sha256": read["sha256"],
                               "request_sha256": self.last_request_sha256})
            return self._response(op, extra={"skill": read})
        self.declaration = op
        self.closed = True
        self.events.append({"kind": "declaration", "value": op, "reason": request.get("reason"),
                           "request_sha256": self.last_request_sha256})
        return self._response(op, extra={"closed": True, "declaration": op})

    def receipt(self):
        need(self.closed, "session not closed")
        check = self.executor.check()
        return {
            "protocol": PROTOCOL,
            "phase": self.phase,
            "seed": self.seed,
            "instruction_sha256": digest(self.instruction),
            "program": [{"segment": name, "actions": self.program[name]} for name in self.order],
            "program_sha256": digest([[name, self.program[name]] for name in self.order]),
            "skill_reads": self.skill_reads,
            "events": self.events,
            "declaration": self.declaration,
            "independent_check": check,
            "autonomous_success": self.declaration == "done" and check["passed"],
            "usage": {"attempts": self.attempts, "control_steps": self.executor.charged_steps,
                      "events": len(self.events)},
        }


def verify(receipt, *, instruction=None):
    need(type(receipt) is dict and receipt.get("protocol") == PROTOCOL, "wrong receipt protocol")
    need(receipt.get("phase") in PHASES and type(receipt.get("events")) is list, "bad receipt")
    need(receipt.get("declaration") in ("done", "give_up"), "missing declaration")
    program = receipt.get("program")
    need(type(program) is list and len(program) <= MAX_SEGMENTS, "bad program")
    names = []
    for segment in program:
        need(set(segment) == {"segment", "actions"}, "bad program segment")
        validate_request({"op": "append", "segment": segment["segment"], "actions": segment["actions"]},
                        receipt["phase"])
        need(segment["segment"] not in names, "duplicate program segment")
        names.append(segment["segment"])
    need(receipt["program_sha256"] == digest([[x["segment"], x["actions"]] for x in program]),
         "program digest drift")
    if instruction is not None:
        need(receipt["instruction_sha256"] == digest(instruction), "instruction drift")
    check = receipt.get("independent_check")
    need(type(check) is dict and type(check.get("passed")) is bool, "missing independent check")
    need(receipt["autonomous_success"] is (receipt["declaration"] == "done" and check["passed"]),
         "success rule drift")
    return True


def self_test():
    skills = {"pick-and-place-v1": "Use a visual check before grasp and after placement."}
    practice = Session(phase="playground", seed=11, instruction="Place pudding in the basket.",
                       executor=FixtureExecutor(goal="basket"), skills=skills)
    practice.request({"op": "read_skill", "skill": "pick-and-place-v1"})
    practice.request({"op": "append", "segment": "approach", "actions":[
        {"kind":"look", "target":"front", "steps":2},
        {"kind":"pick", "target":"pudding", "steps":4},
        {"kind":"move", "target":"basket", "steps":4},
    ]})
    practice.request({"op": "revise", "segment": "approach", "actions":[
        {"kind":"look", "target":"front", "steps":2},
        {"kind":"pick", "target":"pudding", "steps":4},
        {"kind":"move", "target":"basket", "steps":4},
        {"kind":"place", "target":"basket", "steps":4},
    ]})
    practice.request({"op": "done"})
    practice_receipt = practice.receipt()
    verify(practice_receipt, instruction=practice.instruction)
    need(practice_receipt["autonomous_success"], "practice fixture should pass")
    need(sum(event.get("replay", False) for event in practice.events) == 1, "missing practice replay")
    need(practice_receipt["usage"]["control_steps"] == 24, "replay cost was not charged")

    exam = Session(phase="exam", seed=12, instruction="Place pudding in the basket.",
                   executor=FixtureExecutor(goal="basket"), skills=skills)
    try:
        exam.request({"op": "revise", "segment": "x", "actions": []})
    except ValueError:
        pass
    else:
        raise ValueError("exam accepted revise")
    exam.request({"op": "append", "segment": "only", "actions":[
        {"kind":"pick", "target":"pudding", "steps":4},
        {"kind":"move", "target":"basket", "steps":4},
        {"kind":"place", "target":"basket", "steps":4},
    ]})
    exam.request({"op": "done"})
    exam_receipt = exam.receipt()
    verify(exam_receipt, instruction=exam.instruction)
    need(exam_receipt["autonomous_success"], "exam fixture should pass")
    return {
        "protocol": PROTOCOL,
        "status": "passed",
        "playground": {"replay_events": sum(event.get("replay", False) for event in practice.events),
                       "skill_reads": len(practice.skill_reads),
                       "control_steps": practice_receipt["usage"]["control_steps"]},
        "exam": {"revise_rejected": True, "control_steps": exam_receipt["usage"]["control_steps"]},
        "policy_scores_published": False,
        "new_physical_trials": 0,
    }


if __name__ == "__main__":
    print(json.dumps(self_test(), indent=2))
