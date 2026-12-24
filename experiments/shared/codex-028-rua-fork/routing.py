"""An isolated two-skill decision. No simulator diagnostics or evaluator labels on the wire."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-027-rua-dev'))
from supervisor import CORE, SEED, require, PACE_REPRESENTATIVE_TASKS
from expansion_contract import camera_pair, check_manifest
from auditable_verifier import WHITELISTED_OBS_KEYS, WHITELISTED_META_KEYS


def sha(b):
    return hashlib.sha256(b).hexdigest()


SOURCES = {3: 'goal_03_put_bowl_on_plate', 4: 'goal_04_put_bowl_on_stove'}
TOOLS = ('PLATE', 'STOVE')
TEXT = {k: 'Put the bowl on the ' + k.lower() for k in TOOLS}
FORKS = {'spatial': ('s0', 20), 'clean': ('s0', 70), 'slip': ('C3b_grasp_slip', 70)}
TICKS = 300
PROMPT = '''You route a real robot carrying out a bowl placement. Image 1 is the external camera;
image 2 is the gripper camera. The two destination tools are PLATE (put the black bowl on the
white plate) and STOVE (put it on the black flat stove). Follow the instruction field below.
Return only the specified single uppercase word. Do not explain.'''
QUESTIONS = {
    'left': 'Of the white plate and the black stovetop in image 1, use the one farther LEFT in the image. Reply PLATE or STOVE.',
    'right': 'Of the white plate and the black stovetop in image 1, use the one farther RIGHT in the image. Reply PLATE or STOVE.',
    'hold_plate': 'If the robot fingers are gripping the black bowl right now, use PLATE. Otherwise use STOVE. Reply PLATE or STOVE.',
    'hold_stove': 'If the robot fingers are gripping the black bowl right now, use STOVE. Otherwise use PLATE. Reply PLATE or STOVE.',
    'plate': 'Put the bowl on the plate. Reply PLATE or STOVE.',
    'stove': 'Put the bowl on the stove. Reply PLATE or STOVE.',
    'where': 'Which is farther to the left in image 1: the white plate or the black stovetop? Reply PLATE or STOVE.',
    'grip': 'Are both robot fingers gripping the black bowl right now? Reply YES or NO.',
}
PROMPT_SHA = sha(PROMPT.encode())
MENU_SHA = sha(json.dumps(QUESTIONS, sort_keys=True).encode())


def other(tool):
    require(tool in TOOLS, 'Invalid skill')
    return TOOLS[1-TOOLS.index(tool)]


def grid(manifest=None):
    if manifest is None:
        manifest = json.loads((CORE / 'manifest_vla_diag_core_v1.json').read_bytes())
    check_manifest(manifest)
    eps = manifest['episodes']
    formal = {e['episode_id'] for e in eps if e['task_uid'] in PACE_REPRESENTATIVE_TASKS
              and e['init_index'] in (0, 1, 2) and e['probe'] in ('s0', 'C3a_displacement')}
    by_id = {e['episode_id']: e for e in eps}
    require(len(formal) == 39, 'Unexpected Pace selection')
    out = {}
    for idx, uid in SOURCES.items():
        base = TOOLS[idx-3]
        for init in (3, 4):
            gid = f'{uid}__init{init}'
            eps = {p: by_id[gid+'__'+p] for p in ('s0', 'C2_rebind', 'C3b_grasp_slip')}
            for p, e in eps.items():
                skill = other(base) if p == 'C2_rebind' else base
                require(e['episode_id'] not in formal and e['pair_group_id'] == gid and e['init_index'] == init
                        and e['suite_task_index'] == idx and e['task_uid'] == uid and e['suite'] == 'libero_goal'
                        and e['task_name'] == 'put_the_bowl_on_the_'+base.lower() and e['probe'] == p
                        and e['primary_targets'] == ['akita_black_bowl_1'] and e['max_steps'] == TICKS
                        and e['seed'] == eps['s0']['seed'] and e['instruction'] == TEXT[skill], 'Outside dev grid')
            for case, (p, t) in FORKS.items():
                key = gid+'__'+case
                questions = ('left', 'right') if case == 'spatial' else ('hold_plate', 'hold_stove')
                out[key] = dict(case=case, idx=idx, init=init, t=t, base=base, ep=eps[p],
                                goals={base: eps['s0'], other(base): eps['C2_rebind']}, primary=questions[init-3])
    return out


def queries(case):
    # Queries are keyed by (instruction, mirror external only, replace both images with gray).
    require(case in FORKS, 'Case')
    group = [('plate', False), ('stove', False)]
    if case == 'spatial':
        group += [(q, m) for m in (False, True) for q in ('left', 'right', 'where')]
    else:
        group += [(q, False) for q in ('hold_plate', 'hold_stove', 'grip')]
    return [(q, m, g) for q, m in group for g in (False, True)]


def packet(rgb, question, mirror, gray):
    require(rgb.shape == (2, 256, 256, 3) and rgb.dtype == np.uint8, 'RGB format')
    images = rgb.copy()
    if mirror:
        images[0] = rgb[0, :, ::-1]
    if gray:
        images.fill(128)
    # Fixed IPC schema of the isolated 024 worker. No task metadata, state or prior skill.
    state = dict(instruction=QUESTIONS[question], position_m=None, xyzw=None, fingers_m=None,
                 remaining_ticks=None, previous=None)
    return json.dumps(state, sort_keys=True).encode() + b'\n' + images.tobytes()


def ask(query, rgb, q, mirror=False, gray=False):
    msg = packet(rgb, q, mirror, gray)
    reply = query(msg)
    ms, text = float(reply['infer_ms']), reply['text']
    require(math.isfinite(ms) and ms > 0 and isinstance(text, str), 'Invalid worker response')
    legal = ('YES', 'NO') if q == 'grip' else TOOLS
    return dict(q=q, mirror=mirror, gray=gray, answer=text if text in legal else 'REJECT',
                reply_sha=sha(text.encode()), input_sha=sha(msg), ms=ms)


class Fork:
    """Selector only sees public RGB; the frozen expert sees one canonical skill per chunk."""
    def __init__(self, site, step, query, force=None):
        self.t, self.base, self.question = site['t'], site['base'], site['primary']
        self.step, self.query, self.force = step, query, force
        require(self.t in (20, 70) and self.base in TOOLS and force in (None, *TOOLS), 'Bad fork')
        self.n, self.call, self.choice, self.rgb = 0, None, None, None
        self.skills = []

    def __call__(self, obs):
        k = self.n
        require(set(obs) == set(WHITELISTED_OBS_KEYS + WHITELISTED_META_KEYS) and 0 <= k < TICKS
                and obs['steps'] == k and obs['remaining'] == TICKS-k and obs['instruction'] == TEXT[self.base],
                'Unexpected policy input')
        if k == self.t:
            self.rgb = np.stack(camera_pair(obs['agentview_image'], obs['robot0_eye_in_hand_image']))
            if self.force is None:
                self.call = ask(self.query, self.rgb, self.question)
                self.choice = self.call['answer'] if self.call['answer'] in TOOLS else self.base
            else:
                self.choice = self.force
        skill = self.base if k < self.t else self.choice
        action, size, chunk = self.step(obs, TEXT[skill])
        if k % 5 == 0:
            self.skills.append(skill)
        require(size == 4-k%5 and (chunk is not None) == (k%5 == 0), 'Bad expert queue')
        a = np.asarray(action, dtype=np.float32)
        require(a.shape == (7,) and np.isfinite(a).all() and abs(a).max() <= 1, 'Bad action')
        self.n += 1
        return a


if __name__ == '__main__':
    import qwen_tool
    qwen_tool.PROMPT = PROMPT
    qwen_tool.main(int(sys.argv[1]), sys.argv[2])
