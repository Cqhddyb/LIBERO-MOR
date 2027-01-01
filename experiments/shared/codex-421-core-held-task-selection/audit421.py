"""Independent reconstruction from individual bits, not the production grouped tables."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path

D = Path(__file__).resolve().parent
S = D.parent
LOCK,PACE = 'lockstep','pace_budgeted_realtime'
PACE_TASKS = {'spatial_00_between_plate_ramekin','spatial_03_next_to_cookie_box','object_03_chocolate_pudding',
              'object_05_ketchup','goal_03_put_bowl_on_plate','goal_06_put_cream_cheese_in_bowl',
              'l10_02_mug_microwave_close','l10_07_two_mugs_left_right_plates'}


def check(ok):
    if not ok:
        raise ValueError('independent held-out check failed')


def load(path,pin):
    raw = path.read_bytes().replace(b'\r\n',b'\n')
    check(sha256(raw).hexdigest()==pin)
    return json.loads(raw)


def audit():
    results = json.loads((D/'folds.json').read_bytes())
    core = load(S/'vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json',
                '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745')
    original = load(S/'codex-024-b3/ten_policy/ledger.json','b569678945fcdd2394b6f960a8ba5600da74ed03ca13ebea263a59403e89bf4f')
    check(core['seal_audit']['sealed_holdout_touched'] is False and
          core['manifest_sha256']==results['manifest']==original['manifest_sha256'])
    policies = original['models']
    check(results['sources']=={m:v['card_sha256'] for m,v in policies.items()})
    episodes = core['episodes']
    first = {(e['task_uid'],e['init_index']):i for i,e in enumerate(episodes) if e['probe']=='s0'}
    track = [i for i,e in enumerate(episodes) if e['task_uid'] in PACE_TASKS and e['init_index']<3
             and e['probe'] in ('s0','C3a_displacement')]
    check(len(first)==100 and len(track)==39)
    expected = {e['probe'] for e in episodes if e['probe']!='s0'} | {'Pace'}
    check(expected==results['panels'].keys())
    validations = Counter()
    for probe,panel in results['panels'].items():
        timed = probe=='Pace'
        tests = track if timed else [i for i,e in enumerate(episodes) if e['probe']==probe]
        targets = {episodes[i]['task_uid'] for i in tests}
        excluded = {name for name,data in policies.items() if not timed and all(data['core'][i]=='-' for i in tests)}
        choices = set(policies)-excluded
        check(panel['candidates']==sorted(choices) and panel['nc']==sorted(excluded) and panel['tasks']==len(targets)
              and len(tests)==panel['scheduled'] and panel['status']=='eligible')
        def passed(m,i,rule):
            e = episodes[i]
            if rule=='global_clean':
                return int(policies[m]['core'][i])
            if timed:
                return int(policies[m]['tracks'][PACE if rule=='condition' else LOCK][track.index(i)])
            j = i if rule=='condition' else first[e['task_uid'],e['init_index']]
            return int(policies[m]['core'][j])
        for unit,column in [('task','task_uid'),('suite','suite')]:
            item = panel[unit]
            groups = sorted({episodes[i][column] for i in tests})
            if len(groups)<2:
                check(item==dict(status='no_calibration_support',folds=None))
                validations['withheld'] += 1
                continue
            check(item['status']=='evaluated' and item['n']==len(tests) and [f['held'] for f in item['folds']]==groups)
            by_rule,sets = {},{}
            for name in ('global_clean','matched','condition'):
                predictions,selected,lo,hi = [],[],0,0
                for row in item['folds']:
                    hold = row['held']
                    train = [i for i in (first.values() if name=='global_clean' else tests) if episodes[i][column]!=hold]
                    test = [i for i in tests if episodes[i][column]==hold]
                    check(row['n']==len(test) and row['test']==sorted({episodes[i]['task_uid'] for i in test}))
                    scores = {m:sum(passed(m,i,name) for i in train) for m in choices}
                    winners = sorted(m for m,x in scores.items() if x==max(scores.values()))
                    held = {m:sum(passed(m,i,'condition') for i in test) for m in winners}
                    mu = sum(Fraction(v,len(held)) for v in held.values())
                    check(row[name]==dict(best=max(scores.values()),chosen=winners,calibration_n=len(train),
                                          hits=held,expected=str(mu)))
                    predictions.append(mu)
                    selected.append(winners)
                    lo += min(held.values())
                    hi += max(held.values())
                    validations['rule_fold'] += 1
                by_rule[name],sets[name] = predictions,selected
                check(item['totals'][name]==dict(expected=str(sum(predictions)),rate=str(sum(predictions)/len(tests)),
                      min=lo,max=hi,tied_folds=sum(len(v)>1 for v in selected)))
            for ref in ('matched','global_clean'):
                diffs = [a-b for a,b in zip(by_rule['condition'],by_rule[ref],strict=True)]
                changed = sum(a!=b for a,b in zip(sets['condition'],sets[ref],strict=True))
                check(item['versus'][ref]==dict(net=str(sum(diffs)),rate_delta=str(sum(diffs)/len(tests)),
                      wins=sum(v>0 for v in diffs),draws=diffs.count(0),losses=sum(v<0 for v in diffs),changed_sets=changed))
            validations[unit] += len(groups)
    print('verified',dict(validations))


if __name__=='__main__':
    audit()
