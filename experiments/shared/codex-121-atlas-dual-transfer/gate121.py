"""One witnessed pair per unordered object pair and non-plate receiver; test actual dual handovers."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import nullcontext
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-110-atlas-four-workspaces'))
from gate110 import admission, bank, base, configure, encode, need, prior, read, save, sha, verify_assets

GRAPHS = '75dbe7f3b28aa7cba10da815b8a6f110f99b2ed2a5111abfadbbe61ff434f0c6'
SOURCE = HERE.parent/'codex-120-atlas-evidence-coverage'/'graphs.json'
GOALS = ('ap-br','ar-bp')
BUDGET = 560


def choose(rows):
    need(len(rows)==len(bank.SCENES) and {r['scene'] for r in rows}==set(bank.SCENES),'incomplete graph audit')
    groups = defaultdict(list)
    for r in rows:
        graph = bank.SCENES[r['scene']]
        need(graph.arena==r['workspace'] and r['paired'] is (tuple(r['controls_passed'])==GOALS),
             'unwitnessed pair or wrong workspace')
        if r['paired']:
            groups[graph.objects[3],graph.a,graph.b].append(r)
    need(len(groups)==90,'missing receiver and pair')
    counts = Counter()
    for key in sorted(groups,key=lambda k:(len(groups[k]),k)):
        winner = min(groups[key],key=lambda r:(counts[r['workspace']],r['workspace']))
        counts[winner['workspace']] += 1
        yield bank.SCENES[winner['scene']],winner['init']


def schedule():
    policy = base.locked()
    jobs = []
    for pair,(scene,i) in enumerate(choose(read(SOURCE,GRAPHS))):
        for g in (GOALS if pair%2==0 else GOALS[::-1]):
            t = base.sim.Trial(scene.id,i,g)
            jobs.append(dict(slot=len(jobs),pair=pair,scene=scene.id,init=i,goal=g,
                             semantic=scene.detail(g)['semantic_id'],key=t.key(budget=BUDGET,**policy['identity'])))
    keys = {j['key'] for j in jobs}
    need(len(keys)==len(jobs)==len({j['semantic'] for j in jobs})==180 and not keys.intersection(policy['keys']),
         'duplicate semantic goal or request')
    return dict(protocol='atlas-dual-lockstep-v1',source=GRAPHS,identity=policy['identity'],
                budget=BUDGET,horizon=policy['horizon'],jobs=jobs)


def locked():
    plan = schedule()
    need(read(HERE/'plan.json')==plan,'roster drift')
    return plan


def groups(plan):
    for j in plan['jobs'][::2]:
        yield j['pair'],bank.SCENES[j['scene']],j['init']


def report(plan,rows):
    accepted,rejected = [],{}
    for (k,scene,i),evidence in zip(groups(plan),rows,strict=True):
        why = admission.reasons(scene,i,evidence)
        if why:
            rejected[scene.id] = why
        else:
            accepted.append(k)
    return dict(plan=sha(encode(plan)),goals=list(GOALS),pairs=accepted,rejected=rejected,rows=rows)


def measure(root,gpu):
    plan = locked()
    need(verify_assets()==124,'unexpected assets')
    mode = 'egl' if gpu is not None else 'cpu'
    stage = root/mode
    stage.mkdir(parents=True)
    need(configure(stage)==prior()['stack'],'simulator stack drift')
    rows = []
    if gpu is not None:
        cpu = read(root/'cpu.json')
        need(len(cpu)==90,'missing CPU pairs')
    context = nullcontext() if gpu is None else admission.camera.exclusive_device(gpu)
    with context as egl:
        for k,scene,i in groups(plan):
            if gpu is None:
                row = admission.measure_cpu(scene,i,stage/str(k),goals=GOALS)
                why = admission.cpu_reasons(scene,i,row)
            else:
                need(cpu[k]==read(root/'cpu'/f'{k}.json'),'altered CPU measurement')
                views = admission.measure_gpu(scene,i,stage/str(k),egl,goals=GOALS)
                row = dict(start_id=scene.start(i)['start_id'],cpu=cpu[k],gpu=views)
                why = admission.reasons(scene,i,row)
            save(stage/f'{k}.json',row)
            rows.append(row)
            print(mode,k,scene.id,why,flush=True)
    if gpu is None:
        save(root/'cpu.json',rows)
    else:
        save(root/'admission.json',report(plan,rows))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--measure',type=Path)
    mode.add_argument('--verify',type=Path)
    p.add_argument('--gpu',type=int)
    args = p.parse_args()
    if args.freeze:
        save(HERE/'plan.json',schedule())
        plan = locked()
        print(sha(encode(plan)),Counter(s.arena for k,s,i in groups(plan)))
    elif args.verify:
        doc = read(args.verify)
        need(encode(doc)==encode(report(locked(),doc['rows'])),'admission mismatch')
        print(sha(encode(doc)),len(doc['pairs']),doc['rejected'])
    else:
        measure(args.measure.resolve(),args.gpu)
