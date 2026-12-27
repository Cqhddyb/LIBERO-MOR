"""Matched neutral handovers before hybrid control. A strict pass is not a reachability claim."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-155-atlas-fixture-commissioning'))
import run155 as r
from run155 import art, dev, encode, g, geom, need, read, save, sha
from vla_diag_fixture_screen import screen

VERSION = 'atlas-workspace-triplet-v1'
ACTIONS = ('open_top','on')
ROOMS = ('main','kitchen','study')
TRIPLES = tuple(product(('wooden_cabinet','white_cabinet'),(0,3),(0,1)))
LIMITS = [[-.16,.01]]*3 + [[-.005,2.1]]


@dataclass(frozen=True)
class Matched(geom.Inward):
    group: int

    @property
    def id(self):
        return super().id.replace(geom.VERSION,VERSION,1)+f'--group{self.group}'

    def compile(self, actions):
        m,text = super().compile(actions)
        m.update(schema=VERSION,seed=159000+self.group)
        return m,text


@lru_cache(None)
def roster():
    prior = {(s.scene.id,s.layout) for s,_ in geom.panels()}
    prior.update((s.scene.id,s.layout) for s,*_ in dev.roster())
    jobs = []
    for k,(cab,layout,rep) in enumerate(TRIPLES):
        for room in ROOMS:
            s = Matched(art.Scene(room,cab,'butter'),layout,'none',False,k)
            need((s.scene.id,layout) not in prior, 'previously used layout')
            m,text = s.compile(ACTIONS)
            original = geom.Inward(s.scene,s.layout,s.opened,s.knob_on)
            need(original.compile(ACTIONS)[1] == text, 'geometry drift')
            entry = dict(group=k, slot=len(jobs), room=room, cabinet=cab, layout=layout, repeat=rep,
                         request=m['request_id'], bddl=m['bddl_sha256'],seed=m['seed'])
            jobs.append((s,dict(entry,key=sha(encode([VERSION,entry])))))
    need(len(jobs)==len({j['request'] for s,j in jobs})==len({(j['bddl'],j['seed']) for s,j in jobs})==24,
         'repeated reset')
    return tuple(jobs)


def schedule():
    return dict(schema=VERSION, assets=g.EXTRA, neutral_ticks=30, actions=list(ACTIONS), jobs=[j for _,j in roster()])


def locked():
    doc = read(HERE/'plan.json')
    need(encode(doc)==encode(schedule()), 'changed reset roster')
    return doc


def capture(env, s, row):
    m,d = env.sim.model._model, env.sim.data._data
    body = env.env.robots[0].robot_model.root_body
    marks = dev.landmarks(env,row)
    xyz = dict(tcp=marks['tcp'], handle=marks['handles'][0], knob=marks['knob'],
               base=d.xpos[m.body(body).id].tolist(),
               bystander=d.xpos[env.env.obj_body_id[s.scene.bystander+'_1']].tolist())
    labels = geom.owners(env,s)
    world = []
    for idx in range(d.ncon):
        contact = d.contact[idx]
        a,b = (labels[m.geom_bodyid[v]] for v in contact.geom)
        if {a,b} == {'robot',''}:
            world.append(float(contact.dist))
    joints = [np.flatnonzero(m.jnt_qposadr==i).item() for i in row['state']['joints']]
    need(all(m.jnt_limited[j] for j in joints), 'expected four limited joints')
    return dict(reset=row, positions=xyz, cabinet=r.internal(env,row), background=world,
                limits=m.jnt_range[joints].tolist())


def project(i, entry):
    s,job = roster()[i]
    need(set(entry)=={'key','body'} and entry['key']==job['key'], 'wrong handover')
    b = entry['body']
    need(set(b)=={'reset','positions','cabinet','background','limits'} and b['limits']==LIMITS,
         'wrong geometry or joint limits')
    row = b['reset']
    need(set(row)=={'state','geometry'} and set(row['geometry'])=={'axes','contacts'}, 'unexpected observations')
    reasons = g.gate.checks(s,ACTIONS,row['state'])
    axes = np.asarray(row['geometry']['axes'])
    need(axes.shape==(3,3) and axes.dtype.kind=='f' and np.isfinite(axes).all(), 'joint directions')
    if not np.allclose(axes,[0,s.side,0],atol=1e-8,rtol=0):
        reasons.append('direction')
    contacts = row['geometry']['contacts']
    need(contacts == sorted(set(contacts)) and set(contacts)<=geom.PAIRS, 'unknown pairwise contacts')
    if contacts:
        reasons.append('entity_contact')
    strict = screen(row['state']['q30'],b['limits'],b['cabinet'],b['background'],reasons)
    xyz = b['positions']
    need(set(xyz)=={'tcp','base','handle','knob','bystander'}, 'missing landmarks')
    for point in xyz.values():
        need(len(point)==3 and all(type(v) is float and np.isfinite(v) for v in point), 'invalid position')
    offsets = {a+'_from_'+b:[u-v for u,v in zip(xyz[a],xyz[b],strict=True)]
               for a in ('handle','knob','bystander') for b in ('base','tcp')}
    return dict(slot=i, room=job['room'], group=job['group'], offsets_m=offsets, **strict)


def report(rows, pilot=False):
    locked()
    need(len(rows)==(3 if pilot else 24), 'incomplete batch')
    detail = [project(i,x) for i,x in enumerate(rows)]
    by_room = {}
    for room in ROOMS:
        part = [p for p in detail if p['room']==room]
        by_room[room] = dict(starts=len(part), legacy=sum(p['legacy_ok'] for p in part),
                             internal=sum(bool(p['overlap']) for p in part),
                             target=sum(0 in p['overlap'] for p in part),
                             outside=sum(bool(p['outside']) for p in part),
                             background=sum(p['negative_background']>0 for p in part),
                             strict=sum(p['eligible'] for p in part))
    groups = []
    for k in range(len(rows)//3):
        group = detail[3*k:3*k+3]
        first = group[0]['offsets_m']
        change = {p['room']:{key:[x-y for x,y in zip(v,first[key],strict=True)]
                             for key,v in p['offsets_m'].items()} for p in group[1:]}
        groups.append(dict(group=k, all_eligible=all(p['eligible'] for p in group), relative_to_main_m=change))
    return dict(version=VERSION, digest=sha(encode(rows)+b'\n'), neutral_ticks=30*len(rows), physical_trials=0,
                policy_calls=0, by_room=by_room, detail=detail, groups=groups,
                eligible_groups=[v['group'] for v in groups if v['all_eligible']])


def measure(folder, pilot, pin):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='', 'CPU only')
    frozen = locked()
    if pilot:
        need(pin is None, 'unexpected pin')
        earlier = []
    else:
        need(g.digest(pin), 'pilot pin required')
        earlier = read(HERE/'pilot.json',pin)
        report(earlier,True)
    dev.stack(folder)
    save(folder/'release.json',dict(pilot=pilot, pin=pin, roster=sha(encode(frozen))))
    rows = []
    for i in (range(3) if pilot else range(3,24)):
        s,job = roster()[i]
        slot = folder/job['key']
        slot.mkdir()
        save(slot/'attempt.json',job)
        env,row = geom.reset(s,ACTIONS,slot,None)
        try:
            item = dict(key=job['key'],body=capture(env,s,row))
            result = project(i,item)
        finally:
            env.close()
        save(slot/'geometry.json',item)
        rows.append(item)
        print(i,job['room'],result['reasons'],flush=True)
    doc = report(earlier+rows,pilot)
    save(folder/('pilot.json' if pilot else 'rest.json'),rows)
    return doc


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    cmd = p.add_mutually_exclusive_group()
    cmd.add_argument('--freeze',action='store_true')
    cmd.add_argument('--pilot',type=Path)
    cmd.add_argument('--rest',type=Path)
    p.add_argument('--pin')
    a = p.parse_args()
    if a.freeze:
        save(HERE/'plan.json',schedule())
        print(sha(encode(locked())+b'\n'))
    elif a.pilot or a.rest:
        doc = measure((a.pilot or a.rest).resolve(),a.pilot is not None,a.pin)
        print(doc['digest'],doc['by_room'],doc['eligible_groups'])
    else:
        print(sha(encode(locked())+b'\n'))
