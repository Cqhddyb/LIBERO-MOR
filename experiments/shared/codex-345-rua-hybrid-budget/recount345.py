"""Matched, on-fit physical pipe examples. Do not reuse these trial keys."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-341-rua-physical-pipes')]
import vla_diag_rua_hybrid_budget as b
from vla_diag_rua_hybrid_budget import oc, require
import read341 as src

SEAL = 'bd39c8d3c6d8bd66b5b0d28e3e9375cee70f3a44d0542c3018a889918f02f408'


def build():
    raw = src.old.load(src.HERE/'physical.json.gz')
    prior = src.verify(raw, SEAL)
    require(oc.encode(prior)==oc.encode(oc.read(src.HERE/'card.json')), 'prior report changed')
    jobs = src.tickets()
    cases = []
    for i in (0,4):
        reg = jobs[i]['registration']
        pack = src.bundle(reg,raw['trials'][i:i+4])
        cases.append(b.score(pack, oc.pin(reg), oc.pin(pack)))
    require({c['arms'][k]['key'] for c in cases for k in oc.ARMS}=={j['key'] for j in jobs}
            and len({c['plan'] for c in cases})==2, 'not the two original quartets')
    arms = {k:b.add(case['arms'][k]['totals'] for case in cases) for k in oc.ARMS}
    totals = b.add(arms.values())
    t = prior['totals']
    require(totals==b.add(x['totals'] for x in cases) and totals['counts']['decisions']==t['camera_pairs']
            and totals['counts']['grants_returned']==t['returned'] and totals['wall_ns']==t['wall_ns']
            and totals['sim_ns']==t['sim_ns'] and totals['actor_wait_ns']==t['actor_wait_inside_wall_ns']
            and totals['control_parts_ns']['camera']==t['camera_inside_packet_ns']
            and totals['control_parts_ns']['dispatch']==t['dispatch_ns'], 'source totals')
    return dict(source_341=SEAL, on_fit=True, by_quartet=cases, by_permission=arms, totals=totals,
                task_score=None, deployment_time_ns=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--new',type=Path,help='write a new example; otherwise verify publication')
    args = cli.parse_args()
    report = build()
    if args.new:
        with args.new.open('xb') as f:
            f.write(oc.encode(report)+b'\n')
    else:
        require(oc.encode(oc.read(HERE/'budget.json'))==oc.encode(report), 'budget example changed')
    print(b.text(report['by_permission'], report['totals']))
    print('canonical', oc.pin(report))
