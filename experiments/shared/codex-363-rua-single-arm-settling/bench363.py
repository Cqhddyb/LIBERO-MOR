"""Fixed one-arm servo experiment. No robot, task assets, renderer, policy or network here."""
from __future__ import annotations

from hashlib import sha256
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
V = [1., -.8, .6, -.4, .3, -.2, .1]
JOINTS = [f'q{i}' for i in range(7)]
FINGERS = {'plus': [0., .04], 'minus': [0., -.04]}
NAMES = JOINTS + list(FINGERS)
CASES = {'fingers': ([.003], [1.], 40), 'reach': ([.17], [.75], 40),
         'tight': ([.17], [.75], 1), 'sequence': ([.01,.03,-.02,-.12], [.25,.5,1.,.5], 40)}
PIN = '1feec5938202779c61056ae4b218a8b5d1ae3679'
SUB = 'fa00f0ef2bc1d91d594b9aa502c22133c9f538f7'


def need(test, description):
    if not test:
        raise ValueError(description)


def encode(x):
    return json.dumps(x, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()


def pin(x):
    return sha256(x if isinstance(x, bytes) else encode(x)).hexdigest()


def native(case):
    scales, widths, _ = CASES[case]
    return [[x*s for x in V] + [w*.04, -w*.04] for s,w in zip(scales, widths, strict=True)]


def accept(case, tick, args):
    """Check *before* any state change. Never interpolate, clip, fill or partially admit."""
    ref = native(case)
    expected = ref if tick == 0 else [ref[-1]]
    need(type(tick) is int and (tick == 0 or tick >= len(ref)), 'partial first request')
    need(tick + len(expected) <= CASES[case][2], 'budget exhausted')
    full = dict(steps=len(expected), groups={'joint': dict(action_type='qpos', values=expected,
                                                          mask=[[True]*9 for _ in expected])})
    need(encode(args) == encode(full), 'wrong request, channel, mask, type or order')
    return args['groups']['joint']['values']


def xml():
    # A small position-controlled chain, intentionally not a task robot or a contact model.
    axes = ('0 0 1','0 1 0','1 0 0')
    opening = ''.join(f'<body pos="0 0 .05"><joint name="{name}" axis="{axes[i%3]}" '
                      'armature=".4" damping="6"/><geom type="capsule" size=".01" '
                      'fromto="0 0 0 0 0 .05" mass=".05"/>' for i,name in enumerate(JOINTS))
    fingers = ''.join(f'<body pos="{x} 0 .05"><joint type="slide" name="{name}" axis="1 0 0" '
                      'damping="1.5"/><geom type="sphere" size=".006" mass=".05"/></body>'
                      for name,x in zip(FINGERS, (.01,-.01), strict=True))
    drives = ''.join(f'<position joint="{name}" kp="{25 if name in JOINTS else 12}"/>' for name in NAMES)
    return ('<mujoco><option timestep=".002" gravity="0 0 0"><flag contact="disable"/></option>'
            '<worldbody>'+opening+'<site name="tip" pos="0 0 .05"/>'+fingers+'</body>'*7+
            '</worldbody><actuator>'+drives+'</actuator></mujoco>')


def protocol():
    return dict(native={k:native(k) for k in CASES}, cases=CASES, order=NAMES,
                model=pin(xml().encode()), dt=.05, substeps=25, arm_rad=.01, finger_m=.001,
                plugin=PIN, aspire=SUB, enrollment='single-arm-363-v1')


def program(case):
    targets = [row[:7] for row in native(case)]
    return ('# Code block 1: single ordinary arm\n'
            'start = get_robot_state()\n'
            f'path = Trajectory({targets!r}, 0.05, {JOINTS!r}, "fixed", False, start, '
            f'gripper_positions={CASES[case][1]!r}, embodiment="behavior")\n'
            'move = execute_trajectory(path)\n'
            'report = {"ok": move.ok, "steps": move.steps_executed, '
            '"error": None if move.ok else move.error.code.value}')


class Plant:
    def __init__(self):
        import mujoco as mj
        self.mj = mj
        self.model = m = mj.MjModel.from_xml_string(xml())
        need(m.nu == m.nq == m.nv == 9 and [m.joint(i).name for i in range(9)] == NAMES
             and m.actuator_trnid[:,0].tolist() == list(range(9)), 'wrong plant layout')
        self.data = mj.MjData(m)
        self.ticks = 0
        mj.mj_forward(m, self.data)

    def state(self):
        d = self.data
        q = d.qpos.tolist()
        need(abs(d.time - self.ticks / 20) < 1e-10 and not d.ncon, 'clock or contact')
        return dict(tick=self.ticks, q=q, v=d.qvel.tolist(), time=d.time,
                    pose=d.site('tip').xpos.tolist()+d.body(self.model.nbody-3).xquat.tolist(),
                    opening=(q[7]-q[8])/.08)

    def step(self, row):
        self.data.ctrl[:] = row
        self.mj.mj_step(self.model, self.data, nstep=25)
        self.ticks += 1
        self.mj.mj_forward(self.model, self.data)
        return self.state()


def serve(case):
    servo = Plant()
    print(encode(dict(version=servo.mj.__version__, initial=servo.state())).decode(), flush=True)
    for line in sys.stdin:
        rows = accept(case, servo.ticks, json.loads(line))
        print(encode([servo.step(r) for r in rows]).decode(), flush=True)


def metrics(case, states):
    target = native(case)[-1]
    errors = [abs(x-y) for x,y in zip(target,states[-1]['q'],strict=True)]
    a,g = max(errors[:7]), max(errors[7:])
    t = len(states) - 1
    return dict(requested=len(native(case)), charged=t, extra=t-len(native(case)),
                remaining=CASES[case][2]-t, sim_s=t/20, arm_rad=a, finger_mm=1000*g,
                arm_ok=a <= .01, fingers_ok=g <= .001, both=a <= .01 and g <= .001)


def verify(row, case, replay=False):
    need(row['case'] == case and row['program'] == pin(program(case).encode()) and
         row['score'] is None and row['declaration']=='give_up', 'incorrect fixture or score')
    wrapped = 'import math\nreport = {"stage": "start"}\n'+program(case)+'\nresult = report\n'
    need(row['wrapped']==pin(wrapped.encode()), 'unexpected wrapper')
    states = row['states']
    need(states[0]['q']==states[0]['v']==[0.]*9, 'nonzero start')
    ref = native(case)
    t = 0
    need(row['requests'] and len(ref) < len(states) <= CASES[case][2]+1, 'empty or excess execution')
    for i, request in enumerate(row['requests']):
        commands = accept(case,t,request['args'])
        t += len(commands)
        need(request['end'] == t and request['ref'] == f'{case}/{i}/{t}' and
             request['feedback'] == pin(states[t]), 'stale or missing feedback')
    need(t+1 == len(states) and all(s['tick']==k and abs(s['time']-k/20)<1e-10 and
         len(s['q'])==len(s['v'])==9 and len(s['pose'])==7 and math.isfinite(s['opening'])
         for k,s in enumerate(states)), 'inconsistent history')
    need(all(type(v) is int and v==t for v in (row['worker']['steps'],row['reported_steps'],row['end_frame'])),
         'worker and host accounting differ')
    need(type(row['worker']['ok']) is bool and row['worker']['ok']==(row['worker']['error'] is None),
         'invalid worker report')
    need(encode(metrics(case,states)) == encode(row['measured']), 'metric drift')
    for s in states:
        need(all(type(x) is float and math.isfinite(x) for x in s['q']+s['v']+s['pose']) and
             s['opening']==(s['q'][7]-s['q'][8])/.08, 'state or measured aperture drift')
    if replay:
        plant = Plant()
        need(plant.mj.__version__==row['mujoco'], 'physics version mismatch')
        # The native control never consumes a policy packet. Use the registered
        # targets, including any held final ticks, not a copy of the sink commands.
        replayed = [plant.state()] + [plant.step(v) for v in ref + [ref[-1]]*(t-len(ref))]
        need(encode(replayed)==encode(states), 'native path or hold replay diverged')
    return dict(worker=row['worker'], **row['measured'])


def check(doc, replay=False):
    need(doc['protocol']==pin(protocol()) and doc['revisions']==[PIN,SUB] and
         doc['external_calls']==0 and doc['task_score'] is None and
         doc['seal']==pin({k:v for k,v in doc.items() if k!='seal'}), 'receipt mismatch')
    wire = ROOT.parent/'codex-359-rua-aspire-wire'
    imports = json.loads((wire/'receipt.json').read_bytes())['source']['imports']
    code = {p.name: pin(p.read_bytes().replace(b'\r\n',b'\n')) for p in
            [ROOT/'worker363.py',ROOT/'bench363.py',wire/'wire359.py',wire/'session359.py']}
    need(doc['code']==code and doc['imports']==imports and
         doc['plan']==pin(dict(protocol=protocol(),code=code,imports=imports)), 'unbound source')
    need(all(row['mujoco']=='4.1.0' for row in doc['sessions']), 'no stub data')
    result = {k:verify(row,k,replay) for k,row in zip(CASES,doc['sessions'],strict=True)}
    reach, tight = doc['sessions'][1:3]
    need(encode(reach['states'][:2])==encode(tight['states']) and
         reach['requests'][0]['args']==tight['requests'][0]['args'], 'different budget pair start')
    return result


if __name__ == '__main__':
    if len(sys.argv)==3 and sys.argv[1]=='plant' and sys.argv[2] in CASES:
        serve(sys.argv[2])
    elif len(sys.argv)==4 and sys.argv[1] in ('verify','replay'):
        doc = json.loads(Path(sys.argv[2]).read_bytes())
        need(doc['seal']==sys.argv[3], 'unregistered file')
        print(json.dumps(check(doc,sys.argv[1]=='replay'), indent=2))
    else:
        print('protocol',pin(protocol()))
