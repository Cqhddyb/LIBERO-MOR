"""Use 190's exact ordered physical panel with the native TBD worker. No Molmo outcome input."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-190-atlas-low-policy-panel'))
import plan190 as first
from plan190 import base, branch, check, encode, need, read, save, sha, slots
from layer121 import RESPONSE
import plan172
import plan177

FIRST = 'ba80eb853ae6e9b383b5f0f753a876a894a003b333ef4dd04d50a97b35640474'


def schedule():
    prior,pin = first.locked()
    old = plan177.locked()[0]
    model = old['identity']
    need(pin == FIRST and old['profile'] == RESPONSE and old['horizon'] == 12 and
         model['reset_seed'] == prior['identity']['reset_seed'] and model['policy'] != prior['identity']['policy'] and
         base.gate.identity(base.gate.NATIVE) == model['adapter'], 'different workers or panel')
    exclude,_ = plan172.old_keys(model)
    for jobs in (plan172.reference()[0]['jobs'],plan172.locked()[0]['jobs'],old['jobs']):
        added = {j['key'] for j in jobs}
        need(len(added) == len(jobs) and exclude.isdisjoint(added), 'old request conflict')
        exclude.update(added)
    need(len(exclude) == 1017, 'unexpected prior inventory including reservations')
    doc = first.make_plan(model,RESPONSE,12,exclude | set(prior['keys']))
    need(encode(doc) == encode(dict(prior,identity=model,profile=RESPONSE,horizon=12,keys=doc['keys'])),
         'scene, seed, observation or goal list changed')
    return doc


@lru_cache(None)
def locked():
    doc = read(HERE/'plan.json')
    need(encode(schedule()) == encode(doc), 'second roster drift')
    return doc,sha(encode(doc))


if __name__ == '__main__':
    if sys.argv[1:] == ['--freeze']:
        save(HERE/'plan.json',schedule())
    print('PLAN',locked()[1],'CALLS',sum((branch(locked(),i)[0].budget+11)//12 for i in range(240)))
