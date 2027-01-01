"""No production imports. Recompute each choice directly from eligible bit positions."""
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import sys

D = Path(__file__).resolve().parent
S = D.parent
sys.path.insert(0,str(S/'codex-421-core-held-task-selection'))
from audit421 import check,load,PACE_TASKS,LOCK,PACE


def audit():
    data = json.loads((D/'profile.json').read_bytes())
    profile = data['profile']
    core = load(S/'vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json',
                '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745')
    stored = load(S/'codex-024-b3/ten_policy/ledger.json','b569678945fcdd2394b6f960a8ba5600da74ed03ca13ebea263a59403e89bf4f')
    check(core['seal_audit']['sealed_holdout_touched'] is False)
    policies = stored['models']
    rows = core['episodes']
    clean = {(e['task_uid'],e['init_index']):i for i,e in enumerate(rows) if e['probe']=='s0'}
    ribbon = [i for i,e in enumerate(rows) if e['probe']=='C2_rebind']
    lang = {m:all(v['core'][i]!='-' for i in ribbon) for m,v in policies.items()}
    check(profile['language']==lang and sum(lang.values())==9 and profile['requires']=='language')
    stage = [i for i,e in enumerate(rows) if e['task_uid'] in PACE_TASKS and e['init_index']<3
             and e['probe'] in ('s0','C3a_displacement')]
    check(len(stage)==39 and set(profile['panels'])==set(data['leave_one_out'])==
          ({e['probe'] for e in rows}-{'s0'})|{'Pace'})
    size = Counter()
    for probe,panel in profile['panels'].items():
        timed = probe=='Pace'
        ids = stage if timed else [i for i,r in enumerate(rows) if r['probe']==probe]
        nc = {m for m,v in policies.items() if not timed and all(v['core'][i]=='-' for i in ids)}
        pool = {m for m in policies if lang[m]}-nc
        check(panel['nc']==sorted(nc) and panel['missing_language']==sorted(m for m in policies if not lang[m]) and
              panel['candidates']==sorted(pool) and panel['scheduled']==len(ids))
        scores = {}
        for m in pool:
            source = policies[m]
            base = source['core']
            def val(i,key):
                if timed:
                    return int(source['tracks'][key][stage.index(i)])
                x = clean[rows[i]['task_uid'],rows[i]['init_index']] if key==LOCK else i
                return int(base[x])
            scores[m] = dict(condition={i:val(i,PACE) for i in ids},matched={i:val(i,LOCK) for i in ids},
                             global_clean={i:int(base[i]) for i in clean.values()})
        sensitivity = data['leave_one_out'][probe]
        check(set(sensitivity['if_absent'])==pool)
        for unit,field in [('task','task_uid'),('suite','suite')]:
            labels = sorted({rows[i][field] for i in ids})
            report = panel[unit]
            if len(labels)<2:
                check(report['status']=='no_calibration_support' and report['folds'] is None)
                continue
            check([fold['held'] for fold in report['folds']]==labels)
            for missing in [None]+(sorted(pool) if unit=='task' else []):
                active = pool-{missing}
                totals = {}
                for rule in ('condition','matched','global_clean'):
                    values = []
                    for fold in report['folds']:
                        group = fold['held']
                        fit = {m:sum(v for i,v in scores[m][rule].items() if rows[i][field]!=group) for m in active}
                        selected = sorted(m for m in active if fit[m]==max(fit.values()))
                        hits = {m:sum(v for i,v in scores[m]['condition'].items() if rows[i][field]==group) for m in selected}
                        expect = Fraction(sum(hits.values()),len(hits))
                        if missing is None:
                            check(fold[rule]['hits']==hits and fold[rule]['chosen']==selected and
                                  fold[rule]['expected']==str(expect) and fold[rule]['best']==max(fit.values()))
                        values.append(expect)
                        size['rule_folds'] += 1
                    totals[rule] = str(sum(values))
                if missing is None:
                    check({k:v['expected'] for k,v in report['totals'].items()}==totals)
                else:
                    check(sensitivity['if_absent'][missing]==totals)
                    size['deletions'] += 1
        for ref,summary in sensitivity['versus'].items():
            d = {k:Fraction(v['condition'])-Fraction(v[ref]) for k,v in sensitivity['if_absent'].items()}
            low,high = min(d.values()),max(d.values())
            check(summary==dict(min=str(low),max=str(high),positive=sum(v>0 for v in d.values()),
                  zero=sum(v==0 for v in d.values()),negative=sum(v<0 for v in d.values()),
                  min_when_missing=sorted(k for k,v in d.items() if v==low),
                  max_when_missing=sorted(k for k,v in d.items() if v==high)))
    print('checked',dict(size))


if __name__=='__main__':
    audit()
