"""Auditable RUA bridge with pose, action, language, and stop channels.

Only evaluator-owned observations cross the boundary. The bridge never exposes
task identity, reward, done, success predicates, or simulator handles.
"""

import math

import numpy as np


INPUTS = (
    "agentview_image",
    "robot0_eye_in_hand_image",
    "robot0_eef_pos",
    "robot0_eef_quat",
    "robot0_gripper_qpos",
)
PUBLIC_META = ("instruction", "remaining", "steps", "call_index", "last_op", "last_status")
MAX_STEPS = 280
MAX_BLOCK = 20
POS_SCALE = 0.05
ROT_SCALE = 0.5


class BridgeError(ValueError):
    """A rejected tool request with a stable public error code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise BridgeError("nonfinite_number")
    return float(value)


def _vector(value, size, bound=None):
    if type(value) is not list or len(value) != size:
        raise BridgeError("invalid_vector")
    out = np.asarray([_number(v) for v in value], dtype=np.float64)
    if bound is not None and np.any(np.abs(out) > bound):
        raise BridgeError("out_of_range")
    return out


def _integer(value, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        raise BridgeError("invalid_duration")
    return value


def _quat(value):
    q = _vector(value, 4)
    norm = float(np.linalg.norm(q))
    if not 0.999 <= norm <= 1.001:
        raise BridgeError("invalid_quaternion_norm")
    return q / norm


def _quat_multiply(q1, q0):
    x0, y0, z0, w0 = q0
    x1, y1, z1, w1 = q1
    return np.asarray(
        (
            x1 * w0 + y1 * z0 - z1 * y0 + w1 * x0,
            -x1 * z0 + y1 * w0 + z1 * x0 + w1 * y0,
            x1 * y0 - y1 * x0 + z1 * w0 + w1 * z0,
            -x1 * x0 - y1 * y0 - z1 * z0 + w1 * w0,
        ),
        dtype=np.float64,
    )


def _quat_conjugate(q):
    return np.asarray((-q[0], -q[1], -q[2], q[3]), dtype=np.float64)


def _axis_angle_between(target, current):
    delta = _quat_multiply(target, _quat_conjugate(current))
    delta /= np.linalg.norm(delta)
    if delta[3] < 0.0:
        delta = -delta
    sine = float(np.linalg.norm(delta[:3]))
    if sine < 1e-12:
        return np.zeros(3, dtype=np.float64)
    angle = 2.0 * math.atan2(sine, max(float(delta[3]), 0.0))
    return delta[:3] / sine * angle


def _text(value):
    if type(value) is not str or not value or len(value) > 512:
        raise BridgeError("invalid_message")
    if len(value.encode("utf-8")) > 2048:
        raise BridgeError("message_too_large")
    return value


class Bridge:
    """Evaluator-side tool boundary with explicit physical and language meters."""

    def __init__(self, instruction, obs, step, budget=280):
        if type(instruction) is not str or not instruction:
            raise ValueError("instruction is required")
        if type(budget) is not int or not 1 <= budget <= MAX_STEPS:
            raise ValueError("invalid budget")
        self.instruction = instruction
        self._obs = {key: np.asarray(obs[key]).copy() for key in INPUTS}
        self._step = step
        self.budget = budget
        self.steps = 0
        self.calls = 0
        self.accepted_calls = 0
        self.rejected_calls = 0
        self.messages = []
        self.stopped = False
        self.last_op = None
        self.last_status = "ready"

    def observation(self):
        """Return only the permitted current observation and neutral tool metadata."""
        return {
            "instruction": self.instruction,
            "remaining": self.budget - self.steps,
            "steps": self.steps,
            "call_index": self.calls,
            "last_op": self.last_op,
            "last_status": self.last_status,
            **{key: self._obs[key].copy() for key in INPUTS},
        }

    def _result(self, op, executed=0):
        return {
            "ok": True,
            "op": op,
            "executed_steps": executed,
            "physical_steps": self.steps,
            "remaining": self.budget - self.steps,
            "observation": self.observation(),
        }

    def _advance(self, action):
        action = np.asarray(action, dtype=np.float32)
        if action.shape != (7,) or not np.isfinite(action).all() or np.abs(action).max() > 1.000001:
            raise BridgeError("invalid_action_from_controller")
        new_obs = self._step(action.copy())
        self._obs = {key: np.asarray(new_obs[key]).copy() for key in INPUTS}
        self.steps += 1

    def _check_open(self):
        if self.stopped or self.steps >= self.budget:
            raise BridgeError("episode_ended")

    def request(self, req):
        """Execute a valid request or raise BridgeError without advancing physics."""
        self.calls += 1
        self.last_status = "rejected"
        try:
            self._check_open()
            if type(req) is not dict:
                raise BridgeError("expected_object")
            op = req.get("op")
            if op == "stop" and set(req) == {"op"}:
                self.stopped = True
                self.accepted_calls += 1
                self.last_op, self.last_status = op, "accepted"
                return self._result(op)
            if op == "say" and set(req) == {"op", "channel", "text"}:
                channel = req["channel"]
                if channel not in ("plan", "progress", "uncertain", "complete"):
                    raise BridgeError("invalid_message_channel")
                text = _text(req["text"])
                self.messages.append({"channel": channel, "text": text, "call": self.calls, "step": self.steps})
                self.accepted_calls += 1
                self.last_op, self.last_status = op, "accepted"
                return self._result(op)
            if op == "actions" and set(req) == {"op", "actions"}:
                block = req["actions"]
                if type(block) is not list or not 1 <= len(block) <= MAX_BLOCK:
                    raise BridgeError("invalid_action_block")
                actions = [_vector(row, 7, 1.0).astype(np.float32) for row in block]
                n = len(actions)
                if n > self.budget - self.steps:
                    raise BridgeError("duration_exceeds_budget")
                for action in actions:
                    self._advance(action)
            elif op == "pose" and set(req) == {"op", "xyz", "quat", "grip", "steps"}:
                target_pos = _vector(req["xyz"], 3, 1.0)
                target_quat = _quat(req["quat"])
                grip = req["grip"]
                if type(grip) is not int or grip not in (-1, 1):
                    raise BridgeError("invalid_gripper")
                n = _integer(req["steps"], min(MAX_BLOCK, self.budget - self.steps))
                for _ in range(n):
                    current_pos = np.asarray(self._obs["robot0_eef_pos"], dtype=np.float64)
                    current_quat = _quat(np.asarray(self._obs["robot0_eef_quat"], dtype=float).tolist())
                    delta_pos = np.clip((target_pos - current_pos) / POS_SCALE, -1.0, 1.0)
                    delta_rot = np.clip(_axis_angle_between(target_quat, current_quat) / ROT_SCALE, -1.0, 1.0)
                    self._advance(np.r_[delta_pos, delta_rot, grip])
            else:
                raise BridgeError("unknown_command_or_fields")
            self.accepted_calls += 1
            self.last_op, self.last_status = op, "accepted"
            return self._result(op, n)
        except BridgeError:
            self.rejected_calls += 1
            self.last_op = req.get("op") if isinstance(req, dict) else None
            raise

    def dispatch(self, req):
        """Return a structured rejection suitable for a tool-facing agent loop."""
        try:
            return self.request(req)
        except BridgeError as exc:
            return {
                "ok": False,
                "error": exc.code,
                "physical_steps": self.steps,
                "remaining": self.budget - self.steps,
                "observation": self.observation(),
            }

