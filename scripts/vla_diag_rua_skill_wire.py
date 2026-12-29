"""Fixed-window front-only skill conformance. Compare bytes, not scores.

The caller owns reset/route grants, the simulator, and the independent applied
command log. No model calls occur in this module. For a *full*, uninterrupted
allocation only. A preemption or a partial final block requires its own protocol.
"""
from __future__ import annotations

from hashlib import sha256
import json
import numpy as np

CAM = 'agentview_image'


def _require(test, reason):
    if not test:
        raise ValueError(reason)


def _digest(data):
    return sha256(data).hexdigest()


def _f32(a, steps):
    _require(type(a) is np.ndarray and a.shape == (steps, 7) and a.dtype == np.float32
             and np.isfinite(a).all() and np.abs(a).max() <= 1, 'expected finite normalized float32 actions')
    return a.astype('<f4', copy=False).tobytes()


class FrontSkillWire:
    """One append-only audit per reset; the nonce/instance stays on the host."""
    def __init__(self, instruction, first_rgb, *, horizon, ticks):
        _require(type(ticks) is type(horizon) is int and ticks >= horizon > 0 and ticks % horizon == 0,
                 'expected whole blocks')
        _require(type(instruction) is str and instruction.strip(), 'expected language')
        _require(type(first_rgb) is str and len(first_rgb) == 64 and set(first_rgb) <= set('0123456789abcdef'),
                 'expected independent first render commitment')
        self._header = json.dumps(dict(op='predict', state=dict(instruction=instruction), views=[CAM]),
                                  allow_nan=False).encode() + b'\n'
        self._rgb, self._h, self._ticks = first_rgb, horizon, ticks
        self._packets, self._blocks = [], []
        self._ended = False

    def send(self, packet, rgb):
        """Pass the bytes actually sent to the worker and the original host frame."""
        _require(not self._ended and len(self._blocks) == len(self._packets) < self._ticks // self._h,
                 'missing response or unexpected query')
        _require(type(rgb) is np.ndarray and rgb.shape == (256, 256, 3) and rgb.dtype == np.uint8, 'invalid RGB')
        raw = rgb.tobytes()
        _require(type(packet) is bytes and packet == self._header + raw, 'wrong view, prompt or extra field')
        if not self._packets:
            _require(_digest(raw) == self._rgb, 'first image mismatch')
        self._packets.append(_digest(packet))

    def receive(self, chunk):
        _require(not self._ended and len(self._packets) == len(self._blocks)+1, 'unexpected response')
        self._blocks.append(_f32(chunk, self._h))

    def finish(self, applied):
        """Require bit identity, including signed zero; do not repair the stream."""
        _require(not self._ended, 'already finalized')
        self._ended = True
        _require(len(self._blocks) == len(self._packets) == self._ticks // self._h, 'incomplete allocation')
        actual = _f32(applied, self._ticks)
        _require(b''.join(self._blocks) == actual, 'reordered, dropped or changed command')
        return dict(wire_views={'agentview': self._rgb}, packets=list(self._packets), actions=_digest(actual))


def compare_matched(direct, delegated):
    """Compare two completed audits at the same reset/configuration. No causal attribution."""
    for row in (direct, delegated):
        _require(type(row) is dict and set(row) == {'wire_views', 'packets', 'actions'} and
                 type(row['wire_views']) is dict and set(row['wire_views']) == {'agentview'} and
                 type(row['packets']) is list and row['packets'], 'invalid audit')
        for h in [row['wire_views']['agentview'], row['actions'], *row['packets']]:
            _require(type(h) is str and len(h) == 64 and set(h) <= set('0123456789abcdef'), 'invalid commitment')
    a, b = direct['packets'], delegated['packets']
    _require(len(a) == len(b), 'unequal allocations')
    first = next((i for i, (x, y) in enumerate(zip(a, b), 1) if x != y), None)
    inputs = first is None and direct['wire_views'] == delegated['wire_views']
    return dict(same_inputs=inputs, first_different_packet=first,
                same_actions_given_equal_inputs=direct['actions'] == delegated['actions'] if inputs else None)
