"""Derive missing singles from the measured dual panel, preserving the original episode keys."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-121-atlas-dual-transfer'))
from layer121 import reference, RESPONSE, REFERENCE
from gate121 import admission, bank, base, encode, need, read, sha, save
import run110

INDEX = HERE.parent/'codex-140-atlas-native-coverage'
COVERAGE = '15eb0f80ccfc728ba93d56a2a2aa99eec47bdfee6bea4375e18db021823c93e6'
VERSION = 'atlas-component-controls-v1'
SHARDS = 6


def old_keys(identity):
    initial = base.locked()
    prior, checked = run110.dispatch()
    need(prior['identity'] == initial['identity'] == identity and not checked['rejected'] and
         prior['budget'] == initial['plan']['budget'] == base.TICKS == 280, 'old single layer drift')
    old = {j['key'] for j in prior['jobs']} | set(initial['keys'])
    inventory = read(INDEX/'coverage.json', COVERAGE)
    graphs = read(INDEX/'graphs.json', inventory['graph_index'])
    singles, dual = set(), {}
    for graph in graphs:
        scene = graph['scene']
        for init,goal in graph['tbd_single']:
            key = base.sim.Trial(scene,init,goal).key(budget=base.TICKS,**identity)
            need(key in old and key not in singles,'missing or duplicate historical control')
            singles.add(key)
        for r in graph['tbd_dual']:
            dual[scene,r['init'],r['goal']] = r['controls']
    # The historical zero-intensity check also has a reserved key.
    need(len(singles) == 96 and len(old) == 97 and len(dual) == 178,'unknown historical inventory')
    return old, dual


def schedule():
    parent, proof = reference()
    identity = parent['identity']
    old, dual = old_keys(identity)
    jobs, reused = [], []
    for pair in proof['pairs']:
        batch = []
        row = proof['rows'][pair]
        for source in parent['jobs'][2*pair:2*pair+2]:
            scene,init,goal = (source[k] for k in ('scene','init','goal'))
            evidence = dual.pop((scene,init,goal))
            for atom, flags in zip(goal.split('-'), evidence, strict=True):
                trial = base.sim.Trial(scene,init,atom)
                key = trial.key(budget=base.TICKS, **identity)
                need(flags[1] is (key in old) and (not flags[1] or all(flags[:4])), 'overlap drift')
                batch.append(dict(pair=pair,scene=scene,init=init,goal=atom,key=key,dual_slot=source['slot'],
                                  dual_key=source['key'],start=row['start_id'],proof=sha(encode(row))))
        need({j['goal'] for j in batch} == set(base.sim.ATOMS), 'not a complete pair of assignments')
        if all(j['key'] in old for j in batch):
            reused.append(pair)
            continue
        need(not any(j['key'] in old for j in batch), 'partial overlap: do not rerun')
        for j in batch:
            jobs.append(dict(slot=len(jobs),**j))
    need(not dual and len(reused) == 10 and len(jobs) == len({j['key'] for j in jobs}) == 316 and
         len({j['start'] for j in jobs}) == 79, 'coverage or duplication error')
    return dict(version=VERSION,census=COVERAGE,admission=REFERENCE,profile=RESPONSE,identity=identity,
                budget=base.TICKS,horizon=parent['horizon'],reused_pairs=reused,jobs=jobs),proof


@lru_cache(None)
def locked():
    plan,proof = schedule()
    need(encode(plan) == encode(read(HERE/'plan.json')), 'roster changed')
    return plan,proof,sha(encode(plan))


def slots(shard):
    need(type(shard) is int and -1 <= shard < SHARDS,'unknown shard')
    groups = [0] if shard == -1 else range(shard+1,79,SHARDS)
    return [g*4+i for g in groups for i in range(4)]


def branch(slot):
    plan, proof, _ = locked()
    need(type(slot) is int and 0 <= slot < len(plan['jobs']), 'outside the new roster')
    j = plan['jobs'][slot]
    trial = base.sim.Trial(j['scene'],j['init'],j['goal'])
    admission_row = proof['rows'][j['pair']]
    need(slot == j['slot'] and j['pair'] in proof['pairs'] and j['proof'] == sha(encode(admission_row))
         and j['key'] == trial.key(budget=plan['budget'],**plan['identity']) and
         j['start'] == trial.scene.start(j['init'])['start_id'], 'unbound request')
    return trial, j, admission_row


def ticket(slot):
    j = branch(slot)[1]
    return dict(slot=slot,roster=locked()[2],profile=RESPONSE,key=j['key'],proof=j['proof'],parent=j['dual_key'])


def check(slot,doc):
    t,j,pair = branch(slot)
    plan = locked()[0]
    need(set(doc) == {'ticket','result','exclusive_at_end'} and doc['exclusive_at_end'] is True and
         encode(doc['ticket']) == encode(ticket(slot)), 'incorrect ticket or shared device')
    row = doc['result']
    base.clock(row['online'],plan['horizon'])
    meta = base.breadth.item(t.scene_id,t.init,t.goal,pair['cpu'][0]['end'])
    result = base.breadth.checked_result(meta,row,plan['budget'],plan['identity'])
    target = bank.inst(t.scene.assignments(t.goal)[0][0])
    need(row['key'] == j['key'] and set(row['physical']['process']['stable_grips']) == {target} and
         len(row['online']['query_ticks']) == 24, 'wrong target or cadence')
    return result


if __name__ == '__main__':
    if sys.argv[1:] == ['--freeze']:
        save(HERE/'plan.json',schedule()[0])
    plan,_,digest = locked()
    print('roster',digest,'new',len(plan['jobs']),'reused starts',len(plan['reused_pairs']))
