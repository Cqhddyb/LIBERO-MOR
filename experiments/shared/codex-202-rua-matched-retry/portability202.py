"""Offline compatibility only. A batch digest is not a lease, a device proof, or a score."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent/'codex-245-atlas-native-complement'
sys.path[:0] = [str(HERE), str(NATIVE)]
import independent202 as retry
from independent202 import get, pin, require
import independent245 as native

PILOT = 'a9739d0f2f2d3244a72fa62855dfc76816d26a8c12ac635488974acc69cd0c13'
REFERENCE = 'bb55576de352dd91b0213e0a4dd783017093b15fa754793779ee57856c8b1e42'
ASSETS = '2f23aa150491cb69f047fca5b921641a6f75a1cdbfd29a2ccaaa73e5457eaab4'
ARMS = {'a':'tbd','b':'molmo'}


def compare_profiles(source,target):
    require(set(source)==set(ARMS) and set(target)==set(ARMS.values()))
    for arm,name in ARMS.items():
        x,y = source[arm],target[name]
        require(pin(x['identity'])==pin(y['identity']) and x['profile']==y['profile'] and
                type(x['chunk']) is type(y['horizon']) is int and
                x['chunk']==y['horizon']=={'a':12,'b':10}[arm])
    return pin(source)


def history_proof(arms,anchor):
    a,b = arms
    require(a['controller']=='a' and b['controller']=='b' and a['key']!=b['key'] and
            a['parent']==anchor['receipt'] and a['reuse'] is None and
            all(pin(a[k])==pin(b[k]) for k in ('index','first_input','parent','hold','rgb','reuse')))
    return pin(dict(source=anchor['source'],parent=anchor['parent'],prefix=anchor['prefix'],
                    state=anchor['reset'],goal=anchor['goal'],arms=arms))


def groups():
    # All groups in the original grant, INCLUDING any that may have since been issued.
    table,origins,_ = retry.inventory()
    allocation = retry.assignment()
    pilot = get(HERE/'pilot.json')
    require(pin(pilot)==PILOT)
    protected = {v['key'] for v in table.values() if v['reuse'] is not None}
    for k in ARMS:
        for i,r in zip(allocation[k,-1],pilot[k],strict=True):
            retry.check(i,r)
            protected.add(r['ticket']['key'])
    require(len(protected)==28)
    batches = []
    seen = set()
    for s in range(12):
        ids = [i for i,_ in allocation['a',s]]
        require(ids==[i for i,_ in allocation['b',s]] and len(ids)==(10 if s<8 else 8))
        require(all(i%2==0 and i+1==j for i,j in zip(ids[::2],ids[1::2],strict=True)))
        keys = [table[i,k]['key'] for k in ARMS for i in ids]
        require(len(set(keys))==len(keys) and not (set(keys)&(protected|seen)))
        seen.update(keys)
        histories = [history_proof([table[i,k] for k in ARMS],origins[i]) for i in ids]
        batches.append(dict(shard=s,starts=len(ids)//2,branches=len(keys),keys=pin(keys),prefixes=pin(histories)))
    require(len(seen)==224 and seen|protected=={r['key'] for r in table.values()})
    return batches


def audit():
    plan = get(HERE/'plan.json')
    other = native.roster()
    require(pin(plan)==retry.PLAN and plan['wall_ns']==180_000_000_000 and
            pin(other)==native.PLAN and (other['ticks'],other['hz'])==(560,20))
    require(native.paired(get(NATIVE/'native-pilot.json'),-1)['ledger']==REFERENCE)
    profile = compare_profiles(plan['profiles'],other['profiles'])
    required = get(HERE.parent/'codex-110-atlas-four-workspaces'/'assets.json')
    require(len(required)==124 and pin(required)==ASSETS)
    shards = groups()
    return dict(plan=retry.PLAN,reference=native.PLAN,profile=profile,assets=ASSETS,
                protected=28,batches=shards,schedule=pin(shards),assembly='two-branches-per-prefix',
                # No dispatch information can be reconstructed from a checkout.
                eligible_now=None,can_issue=False,physical_score=None,clocks_pooled=False)


def implementations():
    """Optional NumPy check; compare published bindings without instantiating a policy."""
    import run202 as r
    import run245 as g
    source,target = r.runner,g.native
    required = get(HERE.parent/'codex-110-atlas-four-workspaces'/'assets.json')
    available = target.g.p.assets()
    require(pin(required)==ASSETS and len(available)==130 and pin(available)==target.first.ASSETS and
            required.items() <= available.items())
    stack = dict(bddl='1.0.1',mujoco='3.4.0',numpy='1.24.3',robosuite='1.4.1')
    require(source.prior()['stack']==target.g.prior()['stack']==stack and
            source.configure is target.g.configure and source.base.sim.exclusive_device is g.exclusive_device and
            source.base.sim.policy_worker is g.sim.policy_worker and
            source.gate.ENTRY==target.gate.ENTRY and source.gate.profile is target.gate.profile and
            r.tbd.gate.NATIVE.entry==target.base.gate.NATIVE.entry and
            r.tbd.policy_profile is target.second.policy_profile)
    registered = r.panel.locked()[0]
    require(pin(registered)==retry.PLAN and pin(g.locked())==native.PLAN)
    for batch in groups():
        s = batch['shard']
        keys = [r.ticket(idx)['key'] for arm in ARMS for idx in r.slots(arm,s)]
        require(pin(keys)==batch['keys'])
    return dict(stack=stack,necessary_assets=len(required),available_assets=len(available),
                reference_asset_set=target.first.ASSETS,bindings_only=True)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--implementations',action='store_true')
    args = parser.parse_args()
    result = audit()
    if args.implementations:
        result['implementation'] = implementations()
    print(json.dumps(result,sort_keys=True,separators=(',',':')))
