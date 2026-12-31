"""Fixed ASPIRE IPC fixture. No free-form program, model or physical executor."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import sys

from PIL import Image

HERE = Path(__file__).resolve().parent
for sibling in ('codex-044-rua-roborsibench-live-host', 'codex-106-robotwin-fastwam-replay',
                'codex-049-rua-aspire-policy-preflight'):
    sys.path.insert(0, str(HERE.parent / sibling))
import archive106
import roborsi_live_host as live
import aspire_policy_preflight as preflight

need, digest = live.need, live.digest
PIN = '1feec5938202779c61056ae4b218a8b5d1ae3679'
SUB = preflight.OFFICIAL_UPSTREAM_COMMIT
NAMES = [f'j{i}' for i in range(6)] + ['gripper']
GROUPS = ('joint', 'right/joint')
CASES = {'practice': (0, 5), 'archive': (1, 111), 'no_revise': (2, 3),
         'main_only': (3, 3), 'overspend': (4, 1)}
MARKER = 'wire359-practice-replay-cost'
INSTRUCTION = 'Non-actuating joint transport fixture. No physical goal.'
KEYS = ['exam/instruction', 'exam/step_budget', 'exam/frame', 'exam/simulation_time_s',
        'view/description', 'view/front/rgb', 'robot/state']
RGB = 'sensor/front/rgb'
ROBOT = {f'robot/{side}/{q}' for side in ('left', 'right') for q in ('qpos', 'qvel')}
META = {'exam/tools', 'exam/generation', 'exam/seed', 'exam/prompts'}
PUBLIC = sorted((set(KEYS) - {'view/front/rgb', 'robot/state'}) | {RGB} | ROBOT | META)
DESC = dict(joint_names=NAMES, control_dt_s=0.05, other_robots={'right': {'joint_names': NAMES}},
            action_types={g: {'qpos': 7} for g in GROUPS})


def commands():
    actions, _, _ = archive106.recover(archive106.source())
    rows = [a['command'] for a in actions if a['source'] == 'policy']
    need(len(rows) == 111 and len(actions) == 131, 'archive partition')
    return rows


def packet(row):
    return {g: dict(action_type='qpos', values=row[i:i+7], mask=[True]*7)
            for g, i in zip(GROUPS, (0, 7))}


def unpack(groups):
    need(type(groups) is dict and tuple(groups) == GROUPS, 'joint groups/order')
    row = []
    for body in groups.values():
        need(type(body) is dict and set(body) == {'action_type', 'values', 'mask'} and
             body['action_type'] == 'qpos', 'qpos only')
        mask, values = body['mask'], body['values']
        need(type(mask) is list and len(mask) == 7 and all(x is True for x in mask), 'joint mask')
        need(type(values) is list and len(values) == 7 and
             all(type(x) is float and math.isfinite(x) for x in values), 'qpos width/type')
        row.extend(values)
    return row


def schedule(case, rows):
    def block(n, subset, *, main=False, steps=1):
        targets = []
        for row in subset:
            pair = {'left': dict(zip(NAMES, row[:7], strict=True))}
            if not main:
                pair['right'] = dict(zip(NAMES, row[7:], strict=True))
            targets.append(pair)
        # Only numerical literals from the pinned archive enter the program.
        code = (f'# Code block {n}: synchronized transport\n'
                f'for target in {targets!r}:\n'
                f'    motion = robot.move_joints(target, steps={steps})\n'
                '    report = {"ok": motion.ok, "steps": motion.steps_executed, '
                '"error": None if motion.ok else motion.error.code.value}')
        return dict(action='append', code=code)
    if case == 'practice':
        replies = [block(1, rows[:1]), block(2, rows[1:2])]
    elif case == 'archive':
        replies = [block(i+1, rows[i*37:i*37+37]) for i in range(3)]
    elif case == 'no_revise':
        replies = [block(1, rows[:1]), dict(block(1, rows[1:2]), action='revise', block=1)]
    else:
        replies = [block(1, rows[:1], main=case == 'main_only', steps=2 if case == 'overspend' else 1)]
    replies.append(dict(action='done' if case in ('practice', 'archive') else 'give_up',
                        reason='End of fixed transport script. No physical verdict.'))
    return replies


def pixels(seed, generation, frame):
    return Image.new('RGB', (16, 12), (seed, generation, frame))


class Session:
    """The sole host for one spawned worker. Only an allowlisted public view is exported."""
    def __init__(self, case, rows, manifest):
        self.case, self.rows = case, rows
        self.seed, self.limit = CASES[case]
        self.phase = 'playground' if case == 'practice' else 'exam'
        self.replies = schedule(case, rows)
        self.generation = self.turn = 0
        self.rgb_cache, self.events, self.handles = {}, [], set()
        self.current = [0.0]*14
        self.pending_ref = self.declaration = None
        self.closed = False
        self.sink = []
        config = live.HostConfig(self.phase, self.seed, dict(suite='ipc_fixture', task_id=0,
            seed_index=self.seed, init_state_id=0, sealed_holdout_touched=False), tuple(KEYS),
            self.limit, manifest)
        self.host = live.LiveHost(config, observation_provider=self.provide, action_executor=self.execute)

    def provide(self, frame, keys):
        values = {'exam/instruction': INSTRUCTION, 'exam/frame': frame,
                  'exam/step_budget': dict(remaining=self.host.remaining_steps, total=self.limit),
                  'exam/simulation_time_s': frame * DESC['control_dt_s'], 'view/description': DESC,
                  'robot/state': {f'robot/{s}/{q}': self.current[i:i+7] if q == 'qpos' else [0.0]*7
                                  for s, i in [('left', 0), ('right', 7)] for q in ('qpos', 'qvel')}}
        if 'view/front/rgb' in keys:
            key = self.generation, frame
            if key not in self.rgb_cache:
                buf = io.BytesIO()
                pixels(self.seed, *key).save(buf, format='PNG')
                self.rgb_cache[key] = buf.getvalue()
            values['view/front/rgb'] = self.rgb_cache[key]
        return {k: values[k] for k in keys}

    def execute(self, groups, steps):
        row = unpack(groups)
        need(steps == 1, 'fixture step count')
        self.current = row
        self.sink.append(dict(qpos=digest(row), groups=digest(groups), grippers=digest(row[6::7])))
        return dict(executed_steps=steps, simulation_steps=0)  # no physics

    def read(self, args, event):
        keys = args['keys']
        keys = [keys] if isinstance(keys, str) else keys
        need(set(args) <= {'keys', 'ref'} and type(keys) is list and keys and
             len(keys) == len(set(keys)) and set(keys) <= set(PUBLIC), 'atomic read denied')
        mapped = {k: ('view/front/rgb' if k == RGB else 'robot/state' if k in ROBOT else k)
                  for k in keys if k not in META}
        ref = args.get('ref')
        need(ref == self.pending_ref and (not ref or 'exam/frame' in keys), 'missing/stale action feedback')
        event.update(keys=keys, feedback=ref is not None)
        values = self.host.read(list(dict.fromkeys(mapped.values())), ref=ref) if mapped else {}
        self.pending_ref = None
        tools = ['read', 'action', 'done', 'give_up'] + (['reset', 'finish'] if self.phase == 'playground' else [])
        meta = {'exam/seed': self.seed, 'exam/generation': self.generation,
                'exam/tools': tools, 'exam/prompts': {'task_name': 'wire359'}}
        items, media = {}, []
        for k in keys:
            if k == RGB:
                media.append(values[mapped[k]])
                items[k] = dict(index=0, format='png')
                event['pixels'] = digest(Image.open(io.BytesIO(media[0])).tobytes())
            elif k in ROBOT:
                items[k] = dict(value=values[mapped[k]][k])
            else:
                items[k] = dict(value=meta[k] if k in meta else values[mapped[k]])
        return dict(items=items), media

    def coding(self, args, images, event):
        role = args['handle']
        need(role in self.handles, 'unknown coding handle')
        event['role'] = role
        if role == 'aspire-coordinator':
            need(not images and self.declaration == 'done', 'curation order')
            reply = dict(entries=[dict(topic='time-budget.md', attempt=2, trigger=MARKER,
                                       evidence='Repeated commands are charged after reset.')])
        else:
            need(self.turn < len(self.replies) and len(images) == 1, 'unexpected turn/media')
            image = Image.open(io.BytesIO(images[0]))
            need(image.mode == 'RGB' and image.size == (16, 12) and image.tobytes() ==
                 pixels(self.seed, self.generation, self.host.frame).tobytes(), 'stale worker image')
            event.update(pixels=digest(image.tobytes()), inherited=MARKER in args['prompt'],
                         rejected='Turn rejected without execution.' in args['prompt'])
            reply = self.replies[self.turn]
            self.turn += 1
            event['reply'] = reply['action']
        return {'output': json.dumps(reply, allow_nan=False), 'returncode': 0}

    def record(self, args, event):
        kind, details = args['kind'], args['details']
        self.host.record_policy_evidence(kind)
        event['kind'] = kind
        if kind == 'program':
            need(sha256(details['source'].encode()).hexdigest() == details['sha256'], 'source digest')
            event.update(program=details['sha256'], attempt=details['attempt'])
        elif 'decision' in details:
            event.update(decision=details['decision']['action'])
            if self.phase == 'exam':
                event['library'] = details['library']
            else:
                need(details['added'] == [MARKER], 'missing fixture note')
                event['notes_added'] = len(details['added'])
        else:
            need(details['ok'] is True, 'worker execution error: ' + str(details.get('error'))[:300])
            event.update(program=details['sha256'], attempt=details['attempt'],
                         steps=details['steps'], result=details['result'], end=details['frame'])
        return {}

    def dispatch(self, tool, args, images):
        need(not self.closed and (tool == 'model.coding' or not images), 'out of session/media')
        if self.pending_ref:
            need(tool == 'read', 'action feedback must come first')
        if self.declaration:
            need(self.phase == 'playground' and tool in ('read', 'model.coding', 'policy.record', 'finish'),
                 'post-settlement control')
        event = dict(tool=tool, frame=self.host.frame, generation=self.generation, left=self.host.remaining_steps)
        self.events.append(event)
        if tool == 'read':
            return self.read(args, event)
        if tool == 'model.open':
            role = args['role']
            need(role not in self.handles and (role == 'aspire-worker' or
                 (role == 'aspire-coordinator' and self.phase == 'playground')), 'bad role')
            self.handles.add(role)
            event['role'] = role
            answer = {'handle': role}
        elif tool == 'model.coding':
            answer = self.coding(args, images, event)
        elif tool == 'policy.record':
            answer = self.record(args, event)
        elif tool == 'action':
            need(set(args) == {'groups', 'steps'} and type(args['steps']) is int and
                 args['steps'] == 1 and self.host.remaining_steps > 0, 'invalid or over-budget action')
            answer = self.host.action(args['groups'], steps=args['steps'])
            self.pending_ref = answer['observation_ref']
            need(self.pending_ref and answer['execution_state'] == 'executed', 'unconfirmed sink')
            event.update(self.sink[-1], steps=answer['executed_steps'], end=answer['end_frame'])
        elif tool == 'reset':
            need(args == dict(seed_mode='same', include_settled_attempt=True), 'reset type')
            self.host.reset()
            self.current = [0.0]*14
            self.generation += 1
            answer = {'generation': self.generation}
        elif tool in ('done', 'give_up'):
            need(args['seed_mode'] == 'same' and args['declaration_source'] == 'agent' and
                 args['reason'] == self.replies[-1]['reason'], 'unexpected declaration')
            event['source'] = args['declaration_source']
            self.declaration = tool
            answer = getattr(self.host, tool)(reason=args['reason'], declaration_source=event['source'],
                include_settled_attempt=args.get('include_settled_attempt', False))
            if self.phase == 'playground':
                # Policy reads this slot only for selection among seeds. There is one, unscored.
                answer.update(generation=self.generation, score=None)
            else:
                self.closed = True
        elif tool == 'finish':
            need(self.declaration and args['status'] == self.declaration and
                 args['generation'] == self.generation and args['declaration_source'] == 'agent', 'submit')
            self.host.finish(status=args['status'], declaration_source=args['declaration_source'])
            self.closed = True
            answer = {'submitted': True}
        else:
            raise ValueError('unsupported tool: ' + tool)
        return answer, []

    def receipt(self):
        need(self.closed and not self.pending_ref and self.turn == len(self.replies), 'incomplete session')
        raw = self.host.build_receipt(independent_check_passed=False, wall_ms=0.0)
        # 044 requires a boolean. False here is fail-closed, not an observed checker failure.
        need(not raw['trace']['autonomous_success'] and not raw['trace']['timing']['simulation_steps'], 'scored')
        return dict(case=self.case, seed=self.seed, limit=self.limit, phase=self.phase,
                    events=self.events, counts=dict(Counter(e['tool'] for e in self.events)),
                    captures=len(self.rgb_cache), host_events=digest(raw['trace']['events']),
                    host_receipts=digest(raw['request_receipts']), remaining=self.host.remaining_steps,
                    independent_check=None, skill_use=None, score=None)
