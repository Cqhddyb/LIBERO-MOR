"""AT09j: an evaluator-side demonstration registry and paired exam schedule."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re

import numpy as np

from bank_audit import HERE, encode, need, sha
from native_reset import configure, save
from reset_census import prior
import visual_composition as visual
import vla_diag_atlas_rgbd as sensor

PROTOCOL = 'AT09j-dual-frozen-experience-v1'
PIN = '279f451d53d6f5dcd072f24d92d2117ef067e2d072503055828b03f5c24d697e'
ARMS = ('none','direct','prerequisites')
DEMO = 1
EXAM = (0,2,3,4)
ROUTES = visual.BRANCHES
ORDER = ('Put the chocolate pudding on the plate and the cream cheese in the basket.',
         'Put the chocolate pudding in the basket and the cream cheese on the plate.')
UPDATE = ('Keep both destinations as originally requested.',
          'Correction: swap the two destinations. Each package must go where the other was originally going.')


def controls():
    raw = (HERE/'visual_composition.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==PIN,'composition pin')
    doc = visual.report(json.loads(raw)['rows'])
    need(encode(doc)+b'\n'==raw and doc['summary']['all']['both_witnessed']==5,'not a paired control panel')
    return {(r['init'],r['goal']):r for r in doc['rows']}


@dataclass(frozen=True)
class Lesson:
    # The three fields below stay on the evaluator side. Only `text` is policy-visible.
    order: int
    arm: str
    sources: tuple[str,...]
    text: str

    @property
    def pin(self):
        return sha(encode([PROTOCOL,self.order,self.arm,self.sources,self.text]))

    def record(self):
        return dict(arm=self.arm,order=self.order,pin=self.pin,source_keys=list(self.sources),
                    ticks=0 if not self.sources else 560,text_sha256=sha(self.text.encode()))


def library():
    dual = controls()
    single = {(r['init'],r['goal']):r for r in visual.previous()['rows']}
    exam_keys = {v['key'] for (i,g),v in dual.items() if i in EXAM}
    lessons = {}
    for order,g in enumerate(ROUTES):
        atoms = g.split('-')
        tools = [visual.SCENE.detail(k)['instruction'] for k in atoms]
        sources = tuple(single[DEMO,k]['key'] for k in atoms)
        # No posterior labels, implicit selection by exam outcomes, or program state.
        for arm,keys,text in (
            ('none',(), 'No practice demonstrations.'),
            ('direct',(dual[DEMO,g]['key'],), 'One earlier two-package demonstration.\nInstruction: '+ORDER[order]+
             '\nTool 1: '+tools[0]+'.\nTool 2: '+tools[1]+'.'),
            ('prerequisites',sources,'Two earlier independent one-package demonstrations.\n'+
             '\n'.join('Instruction: '+t+'. Tool: '+t+'.' for t in tools))):
            need(not set(keys)&exam_keys,'practice/exam overlap')
            lessons[order,arm] = Lesson(order,arm,keys,text)
    need(len(lessons)==6 and len({k for l in lessons.values() for k in l.sources})==6,'practice coverage')
    return lessons


@dataclass(frozen=True)
class Case:
    init: int
    order: int
    swap: int
    lesson: Lesson

    def __post_init__(self):
        need(self.init in EXAM and self.order in (0,1) and self.swap in (0,1)
             and self.order==self.lesson.order and self.lesson.arm in ARMS,'invalid exam assignment')

    @property
    def key(self):
        return sha(encode([PIN,self.init,ORDER[self.order],UPDATE[self.swap],self.lesson.pin]))

    @property
    def goal(self): return ROUTES[self.order ^ self.swap]


def schedule():
    lessons = library()
    # Interleave conditions; no acquisition, feedback or write occurs between exam cells.
    jobs = [Case(i,j,s,lessons[j,arm]) for i in EXAM for j in range(2) for s in range(2) for arm in ARMS]
    need(len({c.key for c in jobs})==48,'exam collision')
    registry = dict(protocol=PROTOCOL,atomic=visual.SOURCE,dual=PIN,practice_layout=DEMO,exam_layouts=list(EXAM),
                    lessons=[l.record() for l in lessons.values()],keys=[c.key for c in jobs])
    return jobs,registry


def verify_views(rows,layouts):
    need(layouts in (EXAM,(DEMO,)), 'no mixed practice and exam views')
    source = controls()
    selected = [source[i,g] for i in layouts for g in ROUTES]
    need(len(rows)==len(selected)==2*len(layouts),'incomplete observation bank')
    for r,ctrl in zip(rows,selected,strict=True):
        d = ctrl['data']
        need(set(r)=={'control','pick','first','end','before','after'} and r['control']==ctrl['key'] and
             r['pick']==d['pick'] and r['first']==d['first'] and
             r['end']==[d['physical'][k] for k in ('commands','states')],'branch alignment')
        for name in ('before','after'):
            need(len(r[name])==2 and all(re.fullmatch('[a-f0-9]{64}',v) for v in r[name]),'camera pair')
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        need(a['before']==b['before'] and a['pick']==b['pick'] and a['after']!=b['after'],'ambiguous observation fork')


def report(rows):
    _,registry = schedule()
    verify_views(rows,EXAM)
    return dict(registry=registry,rows=rows,summary=dict(exam_cells=48,distinct_orders=2,exam_starts=4,
                branch_replays=8,matched_rgb_prefixes=4,practice_starts=1,new_policy_calls=0,new_physical_trials=0))


def read_images(env,renderer):
    images = np.stack([sensor.observe(env,name,renderer)['color'] for name in sensor.CAMERAS])
    need(images.shape==(2,256,256,3) and images.dtype==np.uint8,'RGB readout')
    return images


def render(root,source,ctrl):
    import mujoco as mj
    key = ctrl['key']
    folder = root/key
    folder.mkdir()
    entry = source/key
    need(encode(ctrl)+b'\n'==(entry/'receipt.json').read_bytes(),'different antecedent')
    actions = np.load(entry/'actions.npy',allow_pickle=False)
    need(actions.shape==(560,7) and actions.dtype==np.float32 and np.isfinite(actions).all() and
         abs(actions).max()<=1 and sha(actions.tobytes())==ctrl['data']['physical']['commands'],'action pin')
    t = visual.pc.request(ctrl['init'],ctrl['goal'])
    env = visual.pc.smoke.handover(t,entry,None)
    result = dict(control=key)
    try:
        model = env.sim.model._model
        model.vis.quality.offsamples = 0
        renderer = mj.Renderer(model,height=256,width=256)
        try:
            states = []
            for k,u in enumerate(actions,1):
                env.env.step(u.copy())
                visual.pc.check_sim_healthy(env)
                states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
                if k in (140,280,560):
                    name = {140:'pick',280:'first',560:'end'}[k]
                    result[name] = [sha(actions[:k].tobytes()),sha(encode(states))]
                    expected = ctrl['data'][name] if k!=560 else [ctrl['data']['physical'][x] for x in ('commands','states')]
                    need(result[name]==expected,'different simulation')
                if k in (140,560):
                    label = 'before' if k==140 else 'after'
                    view = read_images(env,renderer)
                    with (folder/(label+'.npy')).open('xb') as stream: np.save(stream,view,allow_pickle=False)
                    result[label] = [sha(x.tobytes()) for x in view]
        finally:
            renderer.close()
    finally:
        env.close()
    save(folder/'view.json',result)
    return result


def run(root,source):
    root.mkdir(parents=True)
    need(os.environ['CUDA_VISIBLE_DEVICES']=='' and configure(root)==prior()['stack'],'CPU only')
    sensor.software_device()
    _,registry = schedule()
    save(root/'frozen.json',registry)
    records = controls()
    rows = []
    for i in EXAM:
        for g in ROUTES:
            rows.append(render(root,source,records[i,g]))
            print('RENDER',len(rows),flush=True)
    result = report(rows)
    save(root/'experience_bank.json',result)
    print(result['summary'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    for k in ('run','verify'): mode.add_argument('--'+k,type=Path)
    ap.add_argument('--source',type=Path)
    args = ap.parse_args()
    if args.run: run(args.run.resolve(),args.source.resolve(strict=True))
    else:
        raw = args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc = report(json.loads(raw)['rows'])
        need(encode(doc)+b'\n'==raw,'bank mismatch')
        print(sha(raw),doc['summary'])
