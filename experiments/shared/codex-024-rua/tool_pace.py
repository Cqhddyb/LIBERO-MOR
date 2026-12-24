"""One actual physics tick per callback, using Codex-022 world-frame pose control."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ('codex-022', 'vla-diag-multimodel-and-pace')]
from bridge_v2 import (_quat, _quat_multiply, _vector, _axis_angle_between, BridgeError,
                       MAX_BLOCK, POS_SCALE, ROT_SCALE)
from expansion_contract import camera_pair
from pace_engine import PaceClosedLoopControllerAdapter, make_zero_delta_hold_action


TOOL_ORIGIN = np.array([0., 0., 1.])


def public_input(obs, previous):
    def vector(k, n):
        x = np.asarray(obs[k])
        if x.shape != (n,) or not np.isfinite(x).all():
            raise ValueError(f'Invalid {k}')
        return x.round(5).tolist()
    state = dict(instruction=str(obs['instruction']), position_m=vector('robot0_eef_pos', 3),
                 xyzw=vector('robot0_eef_quat', 4), fingers_m=vector('robot0_gripper_qpos', 2),
                 remaining_ticks=int(obs['remaining']), previous=previous)
    frames = camera_pair(obs['agentview_image'], obs['robot0_eye_in_hand_image'])
    return json.dumps(state, allow_nan=False, sort_keys=True).encode() + b'\n' + b''.join(x.tobytes() for x in frames)


class LocalAgent:
    def __init__(self, python, checkpoint):
        env = {k: os.environ[k] for k in ('CUDA_VISIBLE_DEVICES', 'CUDA_DEVICE_ORDER', 'HOME', 'PATH',
                                          'LD_LIBRARY_PATH', 'OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS') if k in os.environ}
        env.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false',
                   PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
        self.sock, right = socket.socketpair()
        self.sock.settimeout(400)
        with right:
            self.proc = subprocess.Popen([python, str(HERE / 'qwen_tool.py'), str(right.fileno()), str(checkpoint)],
                                         env=env, pass_fds=(right.fileno(),), stdin=subprocess.DEVNULL)
        self.io = self.sock.makefile('rwb')
        try:
            self.info = self.read()
        except Exception:
            self.close()
            raise

    def read(self):
        line = self.io.readline(8192)
        if not line:
            raise RuntimeError('VLM worker exited; inspect private log')
        return json.loads(line)

    def query(self, payload):
        start = time.perf_counter_ns()
        self.io.write(payload)
        self.io.flush()
        response = self.read()
        response['roundtrip_ms'] = (time.perf_counter_ns() - start) / 1e6
        return response

    def close(self):
        self.io.close()
        self.sock.close()
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()


def parse_tool(text, obs):
    if text == 'STOP':
        return None
    cm = r'([+-]?[0-9]{1,2}(?:\.[0-9]{1,2})?)'
    match = re.fullmatch('MOVE ' + (cm + ' ') * 3 + r'([+-]?[0-9]{1,2}) (OPEN|CLOSE)', text)
    if not match:
        raise BridgeError('invalid_command')
    dx, dy, dz = map(float, match.groups()[:3])
    yaw = int(match[4])
    if max(abs(dx), abs(dy), abs(dz)) > 15 or abs(yaw) > 45:
        raise BridgeError('out_of_range')
    xyz = np.asarray(obs['robot0_eef_pos']) - TOOL_ORIGIN + np.array([dx, dy, dz]) / 100.
    half = math.radians(yaw) / 2
    q = _quat_multiply([0, 0, math.sin(half), math.cos(half)], _quat(obs['robot0_eef_quat'].tolist()))
    return _vector(xyz.tolist(), 3, 1.), _quat(q.tolist()), (1 if match[5] == 'CLOSE' else -1)


def pose_tick(target, obs):
    # Same feedback calculation as Bridge.pose; the caller, not this function, steps physics.
    xyz, quat, grip = target
    pos = np.asarray(obs['robot0_eef_pos'], dtype=np.float64) - TOOL_ORIGIN
    q = _quat(obs['robot0_eef_quat'].tolist())
    return np.r_[np.clip((xyz - pos) / POS_SCALE, -1., 1.),
                 np.clip(_axis_angle_between(quat, q) / ROT_SCALE, -1., 1.), grip].astype(np.float32)


class ToolPace(PaceClosedLoopControllerAdapter):
    """Incremental pose tool. Delay consumes real budget before the first feedback tick."""
    def __init__(self, query, mode):
        if mode not in ('lockstep', 'pace_budgeted_realtime'):
            raise ValueError(mode)
        super().__init__(query, mode=mode)
        self.query = query
        self.calls = []
        self.pending = 0
        self.delay = 0
        self.target = None

    def _plan(self, obs):
        prev = None
        if self.calls:
            last = self.calls[-1]
            prev = {k: last[k] for k in ('status', 'tool_ticks')}
            if last['status'] == 'accepted':
                prev['command'] = last['text']
        payload = public_input(obs, prev)
        reply = self.query(payload)
        ms = float(reply['infer_ms'])
        if not math.isfinite(ms) or ms <= 0:
            raise ValueError('Invalid wall-clock measurement')
        self.replan_trigger_steps.append(self.step_index)
        self.replan_latencies_ms.append(ms)
        capped = min(ms, self.soft_timeout_ms)
        self.delay = max(0, math.ceil(capped / self.step_budget_ms) - 1) if self.mode != 'lockstep' else 0
        self.age = capped if self.mode != 'lockstep' else 0.
        try:
            self.target = parse_tool(reply['text'], obs)
            status = 'accepted' if self.target is not None else 'stop'
        except BridgeError as exc:
            self.target, status = None, exc.code
        self.pending = int(obs['remaining']) if status == 'stop' else MAX_BLOCK
        self.calls.append(dict(**reply, status=status, step=self.step_index, delay_ticks=0, tool_ticks=0,
                               hold_ticks=0, input_sha256=hashlib.sha256(payload).hexdigest()))

    def __call__(self, obs):
        self.step_index += 1
        if obs['steps'] != self.step_index - 1 or obs['remaining'] <= 0:
            raise ValueError('Invalid simulator budget')
        if not self.pending:
            self._plan(obs)
        call = self.calls[-1]
        wait = self.delay > 0
        action = make_zero_delta_hold_action(self.prev_gripper)
        if wait:
            self.delay -= 1
            call['delay_ticks'] += 1
            age = call['delay_ticks'] * self.step_budget_ms
        else:
            age = self.age
            self.age += self.step_budget_ms
            self.pending -= 1
            if self.target is not None:
                action = pose_tick(self.target, obs)
                call['tool_ticks'] += 1
            else:
                call['hold_ticks'] += 1
        self.step_obs_ages_ms.append(age)
        self.step_starved_flags.append(wait)
        self.prev_gripper = float(action[-1])
        return action
