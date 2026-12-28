"""An opt-in joint packing goal. Old scene graphs and initial states, new predicate sets.

No assets, simulator, or historical task files are read here. The registry contains
candidates only. For witnessed requests use the separate evaluator receipts.
"""
from __future__ import annotations

import argparse
from pathlib import Path

if __package__:
    from . import vla_diag_atlas_low as low
else:
    import vla_diag_atlas_low as low

bank = low.base
GOAL = 'ar-br'
VERSION = 'atlas-joint-packing-v1'


class Packing(low.LowScene):
    def assignments(self,goal):
        if goal!=GOAL:
            return super().assignments(goal)
        return [(self.a,self.receiver),(self.b,self.receiver)]

    def detail(self,goal):
        info = super().detail(goal)
        if goal==GOAL:
            info['instruction'] = (f'put both the {bank.label(self.a)} and the {bank.label(self.b)} '
                                   f'in the {bank.label(self.receiver)}')
        return info

    def compile(self,i=0,goal=GOAL):
        if type(i) is not int or i!=0 or goal!=GOAL:
            raise ValueError('expected layout 0 and the common receiver')
        info,_ = super().compile(i,goal)
        atoms = ' '.join('('+' '.join(atom)+')' for atom in info['predicates'])
        names = ' '.join(map(bank.inst,(self.a,self.b,self.receiver)))
        text = (self.physical(i)+f"  (:language {info['instruction']})\n  (:obj_of_interest {names})\n"
                f'  (:goal (And {atoms}))\n)\n')
        return dict(info,schema=VERSION,bddl_sha256=bank.sha(text)),text


def scene(scene_id):
    s = low.SCENES[scene_id]
    return Packing(s.arena,s.a,s.b,s.receiver)


def export(scene_id,out):
    meta,text = scene(scene_id).compile()
    out.mkdir(parents=True)
    with (out/'episode.bddl').open('xb') as f:
        f.write(text.encode())
    with (out/'request.json').open('xb') as f:
        f.write(low.line(meta))
    return meta


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene',required=True)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    print(bank.canonical(export(args.scene,args.out)))
