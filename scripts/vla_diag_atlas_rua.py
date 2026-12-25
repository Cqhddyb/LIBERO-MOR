"""AT09a: evaluator-side, documented *subset* of a RoboRSIBench-style Exam.

This is not an SDK, sandbox, IK solver or ASPIRE implementation. Only trusted
host code may hold this object. Forward data (never this object) to a model.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import math
from pathlib import Path
import secrets
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'experiments/shared/codex-022'))
from bridge_v2 import Bridge, INPUTS, MAX_BLOCK

VERSION = 'atlas-exam-pose-v1'
RGB = ('sensor/agentview/rgb', 'sensor/eye_in_hand/rgb')
KEYS = ('exam/instruction', 'exam/step_budget', 'exam/frame', 'exam/phase',
        'exam/simulation_time_s', 'view/description', 'view/arms', *RGB)
ORIGIN = np.array([0., 0., 1.])


@dataclass(frozen=True)
class Response:
    id: str
    result: object
    status: str = 'completed'
    attachments: tuple = ()


class ToolError(ValueError):
    def __init__(self, response):
        self.response = response
        self.code = response.result['code']
        super().__init__(self.code)


def _id():
    return secrets.token_hex(16)


def _fail(code, **info):
    raise ToolError(Response(_id(), dict(code=code, **info), 'failed'))


def _shift(obs, rgb):
    # Never forward the original dict, which also contains privileged fields.
    out = {k: np.array(obs[k], copy=True) for k in INPUTS[2:]}
    for k in INPUTS[:2]:
        if not rgb:
            # The original Bridge stores both keys; do not fabricate camera frames.
            out[k] = np.empty(0, dtype=np.uint8)
            continue
        out[k] = np.array(obs[k], copy=True)
        if out[k].dtype != np.uint8 or out[k].shape != (256, 256, 3):
            raise ValueError('expected Atlas RGB')
    for k, size in zip(INPUTS[2:], (3, 4, 2), strict=True):
        if out[k].shape != (size,) or not np.isfinite(out[k]).all():
            raise ValueError('invalid proprioception')
    if not .999 <= np.linalg.norm(out[INPUTS[3]]) <= 1.001:
        raise ValueError('invalid measured quaternion')
    out[INPUTS[2]] = out[INPUTS[2]] - ORIGIN
    return out


def _pose(groups, n):
    if type(groups) is not dict or set(groups) != {'right_ee'}:
        _fail('TOOL_UNAVAILABLE')
    g = groups['right_ee']
    if type(g) is not dict or set(g) != {'action_type', 'values'} or g['action_type'] != 'pose':
        _fail('INVALID_REQUEST')
    values = g['values']
    if type(values) is not list or len(values) != 8 or any(
            type(x) not in (int, float) or not -1e6 <= x <= 1e6 for x in values):
        _fail('INVALID_REQUEST')
    x, y, z, w, i, j, k, opening = values
    xyz = np.array([x,y,z]) - ORIGIN
    if np.any(abs(xyz) > 1) or not .999 <= math.hypot(w,i,j,k) <= 1.001:
        _fail('INVALID_REQUEST')
    if opening not in (0, 1):  # Do not turn unsupported partial opening into silent binarization.
        _fail('INVALID_REQUEST')
    if type(n) is not int or not 1 <= n <= MAX_BLOCK:
        _fail('INVALID_REQUEST')
    return dict(op='pose', xyz=xyz.tolist(), quat=[i,j,k,w], grip=1 if opening == 0 else -1, steps=n)


class ReceiptBook:
    def __init__(self):
        self.entries = {}

    async def status(self, request_id):
        if type(request_id) is not str or not request_id:
            _fail('INVALID_REQUEST')
        if request_id not in self.entries:
            return Response(_id(), dict(request_id=request_id, status='unknown',
                                        execution_state='unknown', executed_steps=None))
        return Response(_id(), dict(request_id=request_id, status='completed',
                                    receipt=deepcopy(self.entries[request_id])))


class Exam:
    """Single-use trusted host. Clocks are lockstep, never inferred from model latency."""
    phase = 'exam'

    def __init__(self, instruction, observation, step, *, budget=280, rgb=True):
        if type(rgb) is not bool:
            raise ValueError('explicit camera profile required')
        self.policy_available_keys = KEYS if rgb else tuple(k for k in KEYS if k not in RGB)
        self._engine = Bridge(instruction, _shift(observation, rgb), lambda u: _shift(step(u), rgb), budget)
        self._refs = {}
        self._broken = False
        self.request = ReceiptBook()
        self.declaration = None

    def _budget(self):
        e = self._engine
        return dict(limit=e.budget, used=e.steps, remaining=e.budget-e.steps)

    def _current(self):
        if self._broken or self.declaration is not None:
            _fail('SCENE_CLOSED')

    def _ref(self, ref, keys=()):
        if type(ref) is not str or ref not in self._refs:
            _fail('INVALID_REQUEST')
        frame, allowed = self._refs[ref]
        if frame != self._engine.steps or not set(keys) <= allowed:
            _fail('FRAME_EXPIRED')

    def _pin(self, keys):
        # Only the current frame can be reread. No unbounded image cache.
        if len(self._refs) >= 4096:
            _fail('REFERENCE_LIMIT')
        ref = _id()
        self._refs[ref] = self._engine.steps, frozenset(keys)
        return ref

    def _value(self, key):
        e = self._engine
        if key == 'exam/instruction': return e.instruction
        if key == 'exam/step_budget': return self._budget()
        if key == 'exam/frame': return e.steps
        if key == 'exam/phase': return self.phase
        if key == 'exam/simulation_time_s': return e.steps/20.
        if key == 'view/description':
            return dict(control_dt_s=.05, action_groups=['right_ee'], action_types={'right_ee':['pose']},
                        profile=VERSION, target_openings=[0,1], max_steps=MAX_BLOCK)
        if key == 'view/arms':
            obs = e.observation()
            pos = obs[INPUTS[2]] + ORIGIN
            quat = obs[INPUTS[3]][[3,0,1,2]]
            fingers = obs[INPUTS[4]]
            opening = float(np.clip((fingers[0]-fingers[1])/.08, 0., 1.))
            return {'robot':{'right':dict(pose=np.r_[pos,quat].tolist(), gripper=opening)}}
        # Match the existing external Atlas adapter's 180-degree rotation, once.
        return e.observation()[INPUTS[RGB.index(key)]][None,::-1,::-1,:].copy()

    async def read(self, keys, *, ref=None, capture_ref=False, encoded=False):
        self._current()
        one = type(keys) is str
        items = [keys] if one else keys
        if (type(items) is not list or not items or not all(type(k) is str for k in items)
                or len(items) != len(set(items)) or type(capture_ref) is not bool or encoded is not False):
            _fail('INVALID_REQUEST')
        if not set(items) <= set(self.policy_available_keys):
            _fail('PERMISSION_DENIED')
        if ref is not None: self._ref(ref, items)
        value = self._value(keys) if one else {k:self._value(k) for k in keys}
        return Response(_id(), (value, self._pin(items)) if capture_ref else value)

    async def action(self, *, groups, decision_basis, steps=1, capture_ref=True):
        """Require an explicit current-frame basis; never retry an uncertain physical step."""
        self._current()
        if (type(decision_basis) is not dict or set(decision_basis) != {'ref','source'}
                or decision_basis['source'] != 'explicit' or type(capture_ref) is not bool):
            _fail('INVALID_REQUEST')
        ref = decision_basis['ref']
        self._ref(ref)
        command = _pose(groups, steps)
        before = self._budget()
        if steps > before['remaining']:
            _fail('STEP_LIMIT')
        if capture_ref and len(self._refs) >= 4096:
            _fail('REFERENCE_LIMIT')
        request_id = _id()
        start = before['used']
        receipt = dict(request_id=request_id, requested_steps=steps, admitted_steps=steps,
                       start_frame=start, budget_before=before, decision_ref=ref,
                       decision_frame=start, decision_source='explicit')
        try:
            self._engine.request(command)
        except Exception:
            # It is impossible to tell whether the callback advanced before failing.
            self._broken = True
            receipt.update(code='BACKEND_ERROR', execution_state='unknown', executed_steps=None,
                           confirmed_steps=self._engine.steps-start, interrupted=True)
            self.request.entries[request_id] = deepcopy(receipt)
            raise ToolError(Response(request_id, receipt, 'failed')) from None
        receipt.update(execution_state='executed', executed_steps=steps, first_control_frame=start+1,
                       end_frame=self._engine.steps, budget_after=self._budget())
        self.request.entries[request_id] = deepcopy(receipt)
        if capture_ref: receipt['observation_ref'] = self._pin(self.policy_available_keys)
        return Response(request_id, receipt)

    def _declare(self, value):
        self._current()
        self.declaration = value
        return Response(_id(), {'declared':value})  # This is never a simulator verdict.

    async def done(self):
        return self._declare('done')

    async def give_up(self):
        return self._declare('give_up')
