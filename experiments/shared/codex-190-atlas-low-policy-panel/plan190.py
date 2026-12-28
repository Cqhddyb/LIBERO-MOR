"""Freeze six clean trials per matched low workspace, before reading any low policy result."""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/d) for d in ('codex-189-atlas-low-robot-witness',
                                             'codex-182-atlas-molmo-workspaces')]
import card189 as controls
from card189 import encode, g, need, read, save, sha
import plan182 as previous
from plan174 import PROFILE, bank, base, gate
import vla_diag_atlas_low_session as low

WITNESS = '1f7f55ed146514ae24f4b827c9913895837cd5133cfffc6bc8ceb790b214750c'
ASSETS = '9f107f0211a06390a46d169db81bbdec643b9fd7fec1a7b8754c48cee6eb89b7'
SHARDS = 6


def starts():
    witness = controls.check()
    need(sha(encode(witness)) == WITNESS and g.p.read(g.HERE/'plan.json')['assets'] == ASSETS,
         'wrong physical panel')
    eligible = sorted(witness['summary']['eligible_slots'])
    cells = defaultdict(set)
    for k in eligible:
        s = g.scene(k)
        cells[s.arena,s.receiver].add((s.a,s.b))
    common = set.intersection(*cells.values())
    need(len(eligible) == 82 and len(cells) == 4 and len(common) == 10, 'unexpected overlap')
    cpu,egl = controls.r.source.evidence()
    views = {r['slot']:r['branches'][0]['rgb'] for r in egl['rows']}
    rows = []
    for k in eligible:
        s = g.scene(k)
        if (s.a,s.b) not in common:
            continue
        state = cpu['rows'][k]['branches'][0]['state']
        start = s.start(0)
        need(k in egl['passed'] and low.LowTrial(s.id,0,'ap').recorder_scene_id == controls.r.signature(s).id,
             'unadmitted state or changed vocabulary')
        rows.append(dict(slot=k,scene=s.id,start=start['start_id'],seed=start['seed'],offset=g.WORLD[s.arena][2],
                         trace=state['trace'],end=state['end'],rgb=views[k]))
    need(len(rows) == len({r['end'] for r in rows}) == len({r['scene'] for r in rows}) == 40, 'repeated state')
    return rows


def make_plan(identity, profile, horizon, exclude):
    proofs = starts()
    keys = []
    for proof in proofs:
        for goal in bank.ASSIGNMENTS:
            trial = low.LowTrial(proof['scene'],0,goal)
            keys.append(trial.key(budget=trial.budget,**identity))
    need(len(keys) == len(set(keys)) == 240 and set(keys).isdisjoint(exclude), 'prior or repeated request')
    return dict(schema='atlas-low-policy-panel-v1',identity=identity,horizon=horizon,profile=profile,
                cpu=controls.r.source.CPU,egl=controls.r.source.EGL,witness=WITNESS,assets=ASSETS,
                starts=proofs,goals=list(bank.ASSIGNMENTS),keys=keys)


def schedule():
    old,jobs,_,_ = previous.locked()
    identity = gate.identity()
    exclude = {key for key,_ in jobs + previous.reference.locked()[1]}
    need(old['identity'] == identity and len(exclude) == 990 and old['horizon'] == 10, 'previous profile drift')
    return make_plan(identity,PROFILE,old['horizon'],exclude)


@lru_cache(None)
def locked():
    doc = read(HERE/'plan.json')
    need(encode(schedule()) == encode(doc), 'roster drift')
    return doc,sha(encode(doc))


def slots(shard):
    need(type(shard) is int and -1 <= shard < SHARDS, 'unknown shard')
    groups = [0] if shard == -1 else range(shard+1,40,SHARDS)
    return [6*k+j for k in groups for j in range(6)]


def branch(roster, i):
    doc,pin = roster
    need(type(i) is int and 0 <= i < 240, 'unknown slot')
    proof = doc['starts'][i//6]
    trial = low.LowTrial(proof['scene'],0,bank.ASSIGNMENTS[i%6])
    key = trial.key(budget=trial.budget,**doc['identity'])
    need(doc['keys'][i] == key, 'trial key changed')
    ticket = dict(slot=i,key=key,roster=pin,profile=doc['profile'],proof=sha(encode(proof)))
    return trial,proof,ticket


def check(roster, i, doc, *, require_exclusive=True):
    t,_,ticket = branch(roster,i)
    need(set(doc) == {'ticket','exclusive_at_end','result'} and encode(doc['ticket']) == encode(ticket)
         and type(doc['exclusive_at_end']) is bool and (doc['exclusive_at_end'] or not require_exclusive),
         'bad ticket or shared device')
    return low.validate(t,doc['result'],roster[0]['identity'],roster[0]['horizon'])


if __name__ == '__main__':
    if sys.argv[1:] == ['--freeze']:
        save(HERE/'plan.json',schedule())
    plan,pin = locked()
    print('PLAN',pin,'TICKS',sum(branch((plan,pin),i)[0].budget for i in range(240)))
    print('slots',[len(slots(i)) for i in range(-1,SHARDS)],'first',plan['starts'][0]['scene'])
