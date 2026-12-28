"""Opt-in Atlas low workspaces. Never appends to or modifies the original Atlas bank."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations
from pathlib import Path

if __package__:
    from . import vla_diag_atlas as base
else:
    import vla_diag_atlas as base

VERSION = 'atlas-low-v1'
SURFACES = ('coffee_table','floor')
RECEIVERS = ('basket','wooden_tray')


@dataclass(frozen=True)
class LowScene(base.Scene):
    receiver: str

    def __post_init__(self):
        if (self.arena not in SURFACES or self.receiver not in RECEIVERS or
                base.TARGETS.index(self.a)>=base.TARGETS.index(self.b)):
            raise ValueError('unknown workspace, receiver or object pair')

    @property
    def id(self):
        return '--'.join((self.arena,self.receiver,self.a,self.b))

    @property
    def objects(self):
        return self.a,self.b,'plate',self.receiver,base.BYSTANDER

    def start(self,i):
        if type(i) is not int or not 0<=i<len(base.LAYOUTS):
            raise ValueError('unknown start')
        slots = base.LAYOUTS[i]
        if i==4 and int(base.sha(self.a+'--'+self.b)[0],16)%2:
            slots = tuple((x,-y) for x,y in slots)
        key = f'{VERSION}--{self.id}--s{i}'
        return dict(start_id=key,init=i,seed=300_000_000+int(base.sha(key)[:7],16),
                    slots_mm={k:list(v) for k,v in zip(self.objects,slots,strict=True)})

    def physical(self,i):
        # Both rooms use the radius-adjusting TableRegionSampler, not Libero100TableRegionSampler.
        table = self.arena
        lines = [f'(define (problem libero_{table}_manipulation)','  (:domain robosuite)','  (:regions']
        for obj,(x,y) in self.start(i)['slots_mm'].items():
            box = ' '.join(f'{v/1000:.3f}' for v in (x-31,y-31,x+31,y+31))
            lines.append(f'    (slot_{obj} (:target {table}) (:ranges (({box}))))')
        lines.extend([f'    (contain_region (:target {self.receiver}_1))','  )',
                      f'  (:fixtures {table} - {table})','  (:objects'])
        lines.extend(f'    {obj}_1 - {obj}' for obj in self.objects)
        lines.extend(['  )','  (:init'])
        lines.extend(f'    (On {obj}_1 {table}_slot_{obj})' for obj in self.objects)
        return '\n'.join(lines+['  )',''])

    def compile(self,i,goal):
        meta,text = super().compile(i,goal)
        return dict(meta,schema=VERSION,receiver=self.receiver),text


SCENES = {s.id:s for table in SURFACES for r in RECEIVERS for a,b in combinations(base.TARGETS,2)
          for s in (LowScene(table,a,b,r),)}


def rows():
    for scene in SCENES.values():
        for i in range(len(base.LAYOUTS)):
            for goal in base.ASSIGNMENTS:
                yield scene.compile(i,goal)


def line(doc):
    return (base.canonical(doc)+'\n').encode()


def manifest(stream=None):
    h = sha256()
    for meta,_ in rows():
        raw = line(meta)
        if stream is not None:
            stream.write(raw)
        h.update(raw)
    return h.hexdigest()


def export(scene,i,goal,folder):
    if scene not in SCENES:
        raise ValueError('unknown low workspace scene')
    meta,text = SCENES[scene].compile(i,goal)
    folder.mkdir(parents=True)
    (folder/'episode.bddl').write_bytes(text.encode())
    (folder/'request.json').write_bytes(line(meta))
    return meta


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='op',required=True)
    sub.add_parser('scenes')
    sub.add_parser('digest')
    sub.add_parser('manifest').add_argument('--out',type=Path,required=True)
    q = sub.add_parser('export')
    q.add_argument('--scene',required=True)
    q.add_argument('--init',type=int,choices=range(5),required=True)
    q.add_argument('--goal',choices=base.ASSIGNMENTS,required=True)
    q.add_argument('--out',type=Path,required=True)
    a = ap.parse_args()
    if a.op=='scenes':
        print(*SCENES,sep='\n')
    elif a.op=='digest':
        print(manifest())
    elif a.op=='manifest':
        with a.out.open('xb') as stream:
            print(manifest(stream))
    else:
        print(base.canonical(export(a.scene,a.init,a.goal,a.out)))
