"""Recompute fit, role and same-request results. Never start a model from these receipts."""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json

import evaluate152 as e
from evaluate152 import p,ev,x,digest,require
import factor_statistics as stats
import vla_diag_target_rotation as rotation

PILOT = 'ef7f4661e239f1b18f5dfd10b5ae6f5134822ca7d9984f0b30c56b08ff195480'
REST = '6448fd05235a514935edd32dc33abce60cd320122edb751659db5521cd14e979'
ROLES = '180fe4c62a80da92fffa9936e598190c4b1374d625c53b5206fa8aa9d1a1377a'
BASELINE = 'e3e24b98fb38a8c8416d8e1b7b0acb1f6248757fa0f549f5547a47b55e7baa6a'


def studies():
    proof,docs = x.check()
    require(digest(proof)==e.ELIGIBILITY,'unrecognized eligibility')
    cases = [(data,r['visibility']) for data,r in zip(docs,proof['pairs'],strict=True)]
    roster = rotation.roster(cases)
    require(digest(roster)==ROLES,'changed role assignments')
    for key,ref in x.packets().items():
        row = roster[uid(key)]
        require(row['geometry_sha256']==digest(ref) and row['target']==x.example(key)['target'] and
                row['ticks']==235 and row['control_hz']==20 and row['seed']==60500,'wrong reset packet')
    return cases


def uid(key):
    return '-'.join(map(str,key))


def event(key,record):
    value = stats.decode(key,record)
    value.pop('requested')
    rotation.check_event(value)
    return value


def reference():
    def read(name,pin):
        raw = (ev.HERE/name).read_bytes().replace(b'\r\n',b'\n')
        require(sha256(raw).hexdigest()==pin,'unrecognized reference')
        return json.loads(raw)
    training = read('factor_training.json',stats.FIT_PIN)
    doc = read('factor_projection.json',BASELINE)
    stats.validate(doc,training,stats.FIT_PIN)
    source = doc['rows'][0]
    require(source['key']==['A0',0,0] and source['weights']==p.net.BACKBONE['model.safetensors'],
            'not an unmodified baseline')
    values = dict(zip(stats.dev_keys('A0'),source['dev'],strict=True))
    return {uid(k):event(k,values[k]) for k in x.val_keys()}


def load():
    pilot = p.read(p.HERE/'pilot.json')
    require(e.pilots(pilot)==PILOT,'pilot drift')
    raw = gzip.decompress((p.HERE/'validation.json.gz').read_bytes())
    rest = json.loads(raw)
    require(raw==p.encode(rest)+b'\n' and len(rest)==6,'wrong number or encoding of remaining ledgers')
    return pilot,rest


def build(pilot,rest):
    require(e.pilots(pilot)==PILOT and len(rest)==6 and digest(rest)==REST,'missing or changed shard')
    exposure = studies()
    base = reference()
    state_ids,results,fit,arms,seen = {},{},[],[],set()
    refs = ev.baseline()
    for h in range(3):
        keyset = {}
        for lane,doc in zip(e.LANES,(pilot[h],*rest[2*h:2*h+2]),strict=True):
            e.verify(doc,h,lane,state_ids)
            for row in doc['rows']:
                key = tuple(row['key'])
                require((h,key) not in seen,'duplicate rollout')
                seen.add((h,key))
                keyset[key] = event(key,e.audit.metrics(row,key,refs,state_ids))
        require(set(keyset)==set(x.val_keys()+e.fit(h)),'missing or unexpected request')
        receipt = e.proof()['arms'][h]
        weights = receipt['snapshot']
        values = {uid(k):keyset[k] for k in x.val_keys()}
        results[weights] = values
        controls = rotation.count([rotation.check_event(keyset[k]) for k in e.fit(h)])
        fit.append(dict(held=p.DEV[h],initial=receipt['initial'],final=receipt['final'],controls=controls,
                        passed=receipt['loss_lower'] and controls['first']['requested']>=6))
        level = [rotation.check_event(v) for v in values.values()]
        before = [rotation.check_event(base[k]) for k in values]
        arms.append(dict(held=p.DEV[h],weights=weights,all=rotation.count(level),
                         from_unmodified=rotation.changes(before,level)))
    require(len(seen)==384 and len({k[:2] for _,k in seen if k[1]>=40})==30,'invalid denominator')
    report = rotation.report(exposure,results,reference=base)
    require(report['assignment']==ROLES and report['requests']==120 and report['adapted_trials']==360,
            'incomplete role matrix')
    def observed(is_fit):
        scores = [v['score'] for run in pilot+rest for v in run['rows'] if (v['key'][1]<40)==is_fit]
        return dict(n=len(scores),**{name:sum(r[name+'_first'] is not None for r in scores)
                    for name in ('near','touch','grasp','inside','strict')},
                    relaxed_terminal=sum(r['relaxed'] for r in scores))
    boundary = dict(fit_sufficient=all(r['passed'] for r in fit),
                    stage_contrast='descriptive_only' if all(r['passed'] for r in fit) else 'insufficient_in_sample_fit',
                    object_zero_shot_sr=None,architecture_effect=None)
    return dict(boundary=boundary,ever_validation=observed(False),ever_fit=observed(True),
                schema='smol-stage-rotation-card-v1',pilot=PILOT,rest=digest(rest),eligibility=e.ELIGIBILITY,
                projection=BASELINE,new_episodes=len(seen),replayed=len(seen),new_ticks=235*len(seen),
                calls=24*len(seen),fit=fit,fit_passed=sum(v['passed'] for v in fit),by_snapshot=arms,rotation=report)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--publish',action='store_true')
    a = ap.parse_args()
    card = build(*load())
    out = p.HERE/'card.json'
    if a.publish:
        p.write(out,card)
    require(p.read(out)==card,'card differs from observations')
    print(digest(card),card['fit_passed'],'of 3 controls passed')
    for role,v in card['rotation']['all']['levels'].items():
        print(role,'first',v['first']['requested'],'strict',v['strict'],'of',v['n'])
