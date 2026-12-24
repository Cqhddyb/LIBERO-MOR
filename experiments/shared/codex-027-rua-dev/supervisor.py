"""Only the supervisor changes between live and gray; neither receives evaluator feedback."""
from __future__ import annotations

from collections import Counter
import hashlib
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / 'vla-diag-four-suite-core-probes'
sys.path[:0] = [str(HERE.parent / d) for d in ('codex-021', 'codex-024-rua', CORE.name)]
from tool_pace import public_input, parse_tool, pose_tick
from pace_engine import make_zero_delta_hold_action, PACE_REPRESENTATIVE_TASKS
from expansion_contract import check_manifest
from auditable_verifier import WHITELISTED_OBS_KEYS, WHITELISTED_META_KEYS

PROMPT = '''You supervise a tabletop pick-and-place robot using one tool at a time.
The first RGB image is external; the second is the wrist view. Use the instruction, current images,
finger positions, remaining ticks and up to three recent tool calls. Gray images are uninformative.
Return exactly one word: ACT, BACKOFF, RELEASE or STOP. No other text.
ACT: Call a trained visuomotor policy with the current instruction for 20 ticks. It can approach,
grasp, lift, carry, place and recover. Keep calling ACT while it makes progress or when uncertain.
BACKOFF: Open and retract upward 3 cm over 20 ticks to reset a stuck empty grasp. Never while carrying.
RELEASE: Open in place for 20 ticks only if visibly holding the requested object over the receptacle.
STOP: Hold for the rest of the episode only if the object is visibly placed and released.
If the target moves or slips, reassess using the new images. You have no reward signal.'''
PROMPT_SHA = hashlib.sha256(PROMPT.encode()).hexdigest()
ARMS = ('expert', 'live', 'gray')
PROBES = ('s0', 'C2_rebind', 'C1_spatial', 'C1C2_swapped_B', 'C3a_displacement', 'C3b_grasp_slip')
GROUP = 'object_03_chocolate_pudding__init3'
SOURCE = 'pick_up_the_chocolate_pudding_and_place_it_in_the_basket'
SEED = 60100
TICKS, BLOCK = 280, 20
COMMANDS = ('ACT', 'BACKOFF', 'RELEASE', 'STOP')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def select_dev(manifest):
    check_manifest(manifest)
    formal = {e['episode_id'] for e in manifest['episodes'] if e['task_uid'] in PACE_REPRESENTATIVE_TASKS
              and e['init_index'] in (0, 1, 2) and e['probe'] in ('s0', 'C3a_displacement')}
    by_id = {e['episode_id']: e for e in manifest['episodes']}
    selected = [by_id[GROUP + '__' + p] for p in PROBES]
    require(len(formal) == 39 and len(selected) == 6, 'Invalid selection')
    for e in selected:
        require(e['episode_id'] not in formal and e['pair_group_id'] == GROUP and e['max_steps'] == TICKS
                and e['task_name'] == SOURCE and e['suite'] == 'libero_object'
                and e['suite_task_index'] == e['init_index'] == 3, 'Outside the development allowlist')
    return selected


def payload(obs, history, gray=False):
    require(set(obs) == set(WHITELISTED_OBS_KEYS + WHITELISTED_META_KEYS), 'Unexpected observation fields')
    # Project even the local history onto non-privileged, previously executed calls only.
    previous = [{'tool': h['tool'], 'ticks': h['ticks']} for h in history[-3:]]
    require(all(x['tool'] in COMMANDS + ('REJECT',) and x['ticks'] == BLOCK for x in previous), 'Bad history')
    msg = public_input(obs, previous)
    if gray:
        head, rgb = msg.split(b'\n', 1)
        msg = head + b'\n' + bytes([128]) * len(rgb)
    return msg


def invoke(query, msg):
    reply = query(msg)
    ms = float(reply['infer_ms'])
    require(math.isfinite(ms) and ms > 0 and isinstance(reply['text'], str), 'Invalid supervisor response')
    label = reply['text'] if reply['text'] in COMMANDS else 'REJECT'
    return dict(tool=label, input_sha256=hashlib.sha256(msg).hexdigest(),
                rgb_sha256=hashlib.sha256(msg.split(b'\n', 1)[1]).hexdigest(),
                response_sha256=hashlib.sha256(reply['text'].encode()).hexdigest(), infer_ms=ms)


class Supervisor:
    """No dynamic code. All tools last one block except STOP which brakes to the end."""
    def __init__(self, arm, expert_step, query):
        require(arm in ARMS, 'Unknown arm')
        self.arm, self.expert_step, self.query = arm, expert_step, query
        self.calls, self.tick, self.grip = [], 0, -1.
        self.target = None

    def plan(self, obs):
        if self.arm == 'expert':
            call = {'tool': 'ACT'}
        else:
            call = invoke(self.query, payload(obs, self.calls, self.arm == 'gray'))
            if self.arm == 'live':
                shadow = invoke(self.query, payload(obs, self.calls, True))
                require(shadow['rgb_sha256'] != call['rgb_sha256'], 'Missing live images')
                call['shadow'] = shadow  # Counterfactual only, never changes execution or feedback.
        call.update(start=self.tick, ticks=0)
        self.calls.append(call)
        if call['tool'] == 'BACKOFF':
            self.target = parse_tool('MOVE 0 0 3 0 OPEN', obs)

    def __call__(self, obs):
        require(set(obs) == set(WHITELISTED_OBS_KEYS + WHITELISTED_META_KEYS) and self.tick < TICKS
                and obs['steps'] == self.tick and obs['remaining'] == TICKS - self.tick, 'Policy boundary or clock')
        if self.tick % BLOCK == 0 and (not self.calls or self.calls[-1]['tool'] != 'STOP'):
            self.plan(obs)
        call = self.calls[-1]
        tool = call['tool']
        if tool == 'ACT':
            action, size, chunk = self.expert_step(obs, obs['instruction'])
            require(size == 4 - self.tick % 5 and (chunk is not None) == (self.tick % 5 == 0), 'Queue drift')
        elif tool == 'BACKOFF':
            action = pose_tick(self.target, obs)
        else:
            action = make_zero_delta_hold_action(-1. if tool == 'RELEASE' else self.grip)
        action = np.asarray(action, np.float32)
        require(action.shape == (7,) and np.isfinite(action).all() and np.max(np.abs(action)) <= 1, 'Action')
        self.grip = float(action[-1])
        self.tick += 1
        call['ticks'] += 1
        return action

    def counts(self):
        require(self.tick == TICKS and sum(c['ticks'] for c in self.calls) == TICKS, 'Incomplete budget')
        counts = Counter(c['tool'] for c in self.calls)
        counts['expert_ticks'] = counts['ACT'] * BLOCK
        counts['decisions'] = len(self.calls) if self.arm != 'expert' else 0
        counts['shadow_changes'] = sum(c['shadow']['tool'] != c['tool'] for c in self.calls if 'shadow' in c)
        counts['shadow_calls'] = sum('shadow' in c for c in self.calls)
        return dict(counts)


def worker(fd, checkpoint):
    # Reuse the exact offline snapshot checker, RGB processing, greedy BF16 decoder and IPC.
    import qwen_tool
    qwen_tool.PROMPT = PROMPT
    qwen_tool.main(fd, checkpoint)


if __name__ == '__main__':
    worker(int(sys.argv[1]), sys.argv[2])
