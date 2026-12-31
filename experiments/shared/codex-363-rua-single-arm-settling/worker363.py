"""Unmodified official Worker on a single ordinary arm. No model or rendering."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
WIRE = ROOT.parent / 'codex-359-rua-aspire-wire'
sys.path[:0] = [str(ROOT),str(WIRE)]
import bench363 as spec
from bench363 import CASES, JOINTS, FINGERS, NAMES, need, pin, encode
import wire359 as transport

# This configures our socket harness (including its spawned interpreter), not the plugin.
# Do not disguise kinematic data as one of 044's old observation keys.
transport.PUBLIC = sorted(['exam/prompts','exam/instruction','exam/seed','exam/generation',
    'exam/step_budget','exam/tools','exam/simulation_time_s','exam/frame','view/arms',
    'view/kinematics','view/description','robot/left/qpos','robot/left/qvel'])
TEXT = 'Single-arm control fixture. Use the published position targets. No task claim.'
END = 'End of scripted actuator probe; no task verdict.'


def sources():
    return {p.name: pin(p.read_bytes().replace(b'\r\n',b'\n')) for p in
            [Path(__file__), Path(spec.__file__), WIRE/'wire359.py', WIRE/'session359.py']}


def state(t, q):
    return dict(tick=t, q=q, v=[0.]*9, pose=[0.,0.,0.,1.,0.,0.,0.],
                opening=(q[7]-q[8])/.08, time=t/20)


@contextmanager
def executor(case, python):
    if python is None:
        # No physics. A one-tick lag for the tight case exercises the budget exit.
        def stub(tick, args):
            return [state(tick+i+1,row if case!='tight' else [0.]*9)
                    for i,row in enumerate(spec.accept(case,tick,args))]
        yield 'stub', state(0,[0.]*9), stub
        return
    with sp.Popen([str(python),'-B','-I',spec.__file__,'plant',case], stdin=sp.PIPE, stdout=sp.PIPE,
                  env=dict(os.environ, CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS='1')) as proc:
        try:
            first = json.loads(proc.stdout.readline())
            need(first['version']=='4.1.0', 'unregistered MuJoCo version')
            def send(tick,args):
                proc.stdin.write(encode(args)+b'\n')
                proc.stdin.flush()
                return json.loads(proc.stdout.readline())
            yield first['version'],first['initial'],send
            proc.stdin.close()
            need(proc.wait(10)==0, 'physics subprocess failure')
        finally:
            if proc.poll() is None:
                proc.kill()


class Session:
    phase = 'exam'
    def __init__(self, case, version, initial, send):
        self.case, self.version, self.send = case,version,send
        self.limit = CASES[case][2]
        self.states, self.requests = [initial], []
        self.pending = self.result = self.program = None
        self.turn = self.reads = 0
        self.closed = self.decision = self.opened = False

    @property
    def tick(self):
        return len(self.states)-1

    def read(self, args):
        keys = args['keys']
        keys = keys if isinstance(keys,list) else [keys]
        need(set(args)<={'keys','ref'} and keys and len(set(keys))==len(keys) and
             set(keys)<=set(transport.PUBLIC) and args.get('ref')==self.pending, 'key or frame denied')
        s = self.states[-1]
        if self.pending:
            need({'exam/frame','view/arms','robot/left/qpos','robot/left/qvel'}<=set(keys), 'partial feedback')
            self.requests[-1]['feedback'] = pin(s)
            self.pending = None
        self.reads += 1
        data = {'exam/prompts':{'task_name':'servo363'}, 'exam/instruction':TEXT,
                'exam/seed':0, 'exam/generation':0, 'exam/simulation_time_s':s['time'], 'exam/frame':self.tick,
                'exam/tools':['read','action','give_up','done'],
                'exam/step_budget':dict(limit=self.limit,remaining=self.limit-self.tick,used=self.tick),
                'view/description':dict(joint_names=NAMES,control_dt_s=.05,action_types={'joint':{'qpos':9}}),
                'view/kinematics':{'models':{'left':dict(joint_names=JOINTS,gripper=FINGERS)}},
                'view/arms':{'robot':{'left':dict(pose=s['pose'],gripper=s['opening'])}},
                'robot/left/qpos':s['q'], 'robot/left/qvel':s['v']}
        return {'items':{k:{'value':data[k]} for k in keys}}

    def action(self, args):
        need(self.program and not self.result, 'dispatch outside program')
        start = self.tick
        commands = spec.accept(self.case,start,args)
        replies = self.send(start,args)
        need(len(replies)==len(commands) and [s['tick'] for s in replies]==list(range(start+1,start+1+len(commands))),
             'unknown execution')
        self.states.extend(replies)
        self.pending = f'{self.case}/{len(self.requests)}/{self.tick}'
        self.requests.append(dict(args=args,end=self.tick,ref=self.pending))
        return dict(start_frame=start,end_frame=self.tick,execution_state='executed',
                    executed_steps=len(commands),observation_ref=self.pending)

    def record(self, args):
        d = args['details']
        if args['kind']=='program':
            need(not self.program and self.turn==1 and spec.program(self.case) in d['source'] and
                 pin(d['source'].encode())==d['sha256'], 'unbound program')
            self.program = d['sha256']
        elif 'decision' in d:
            need(self.result and self.turn==2 and d['decision']['action']=='give_up' and
                 d['library']==pin({}), 'unexpected decision or skill')
            self.decision = True
        else:
            need(d.get('ok') is True, 'program failed: '+str(d.get('error'))[:350])
            need(d['sha256']==self.program and self.result is None, 'changed program')
            self.result = dict(worker=d['result'],reported_steps=d['steps'],end_frame=d['frame'])
        return {}

    def dispatch(self, tool, args, images):
        need(not images and not self.closed and (self.pending is None or tool=='read'), 'invalid dispatch')
        if tool=='read':
            return self.read(args),[]
        if tool=='model.open':
            need(not self.opened and args['role']=='aspire-worker','invalid handle')
            self.opened = True
            return {'handle':'script363'},[]
        if tool=='model.coding':
            need(args['handle']=='script363' and self.opened and self.turn<2,'unexpected coding turn')
            reply = (dict(action='give_up',reason=END) if self.turn else
                     dict(action='append',code=spec.program(self.case)))
            self.turn += 1
            return {'output':json.dumps(reply),'returncode':0},[]
        if tool=='policy.record':
            return self.record(args),[]
        if tool=='action':
            return self.action(args),[]
        need(tool=='give_up' and self.decision and args['reason']==END and
             args['declaration_source']=='agent', 'unexpected terminal: '+str(args.get('reason',''))[:150])
        self.closed = True
        return {'submitted':True},[]

    def receipt(self):
        need(self.closed and self.result and not self.pending, 'missing termination')
        row = dict(case=self.case,mujoco=self.version,program=pin(spec.program(self.case).encode()),
                   wrapped=self.program,reads=self.reads,requests=self.requests,states=self.states,
                   declaration='give_up',score=None,measured=spec.metrics(self.case,self.states),**self.result)
        print(self.case,spec.verify(row,self.case),flush=True)
        return row


def run(root, python, output, grant):
    source = transport.check_sources(root)
    need((source['roborsi'],source['aspire'])==(spec.PIN,spec.SUB), 'unknown plugin')
    plan = pin(dict(protocol=spec.protocol(),code=sources(),imports=source['imports']))
    if python:
        need(grant==plan and output and not output.exists(), 'new output and registered plan required')
        output.mkdir()
        (output/'issued').write_text(plan,encoding='ascii')
    else:
        need(output is None and grant is None, 'dry run cannot write evidence')
    wire = transport.load_wire(root)
    results = []
    for case in CASES:
        with tempfile.TemporaryDirectory(prefix='servo363-') as tmp:
            folder = Path(tmp)
            (folder/'prompts').mkdir()
            for name in ('protocol','instruction','environments','embodiments','sensors'):
                (folder/'prompts'/f'{name}.md').write_text(TEXT+'\n', encoding='utf-8')
            if python:
                (output/(case+'.spent')).open('xb').close()
            with executor(case,python) as params:
                row = transport.run_case(wire,root,source,folder,Session(case,*params))
            need(not list((folder/'skills').rglob('*')), 'unexpected skill')
            results.append(row)
            if python:
                with (output/(case+'.json')).open('xb') as f:
                    f.write(encode(row)+b'\n')
    need(source==transport.check_sources(root), 'checkout changed')
    print('plan',plan,flush=True)
    if python:
        doc = dict(protocol=pin(spec.protocol()),code=sources(),plan=plan,imports=source['imports'],
                   revisions=[spec.PIN,spec.SUB],external_calls=0,task_score=None,sessions=results)
        doc['seal']=pin(doc)
        spec.check(doc)
        with (output/'receipt.json').open('xb') as f:
            f.write(encode(doc)+b'\n')
        print('receipt',doc['seal'])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--checkout',type=Path,required=True)
    p.add_argument('--physics-python',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--grant')
    a = p.parse_args()
    run(a.checkout.resolve(strict=True),a.physics_python,a.out,a.grant)
