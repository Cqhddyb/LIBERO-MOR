"""Evaluate a model-selection rule on whole held-out Core tasks. No policy is called.

Use independent, complete local self-checks for different named policies, or run
--example for the version-locked ten-policy analysis (plus historical Pace).
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
EXAMPLE = BASE/'experiments/shared/codex-421-core-held-task-selection'
RULES = ('global_clean','matched','condition')
SCHEMA = 'vla-diag-policy-choice-1'


def need(value,message):
    if not value:
        raise ValueError(message)


def project(episodes,records,nc):
    """Only after upstream verification. Refuse missing consumed conditions, not just short rows."""
    need(set(nc)<={e['probe'] for e in episodes} and 's0' not in nc,'unknown NC')
    expected = {e['episode_id']:e for e in episodes if e['probe'] not in nc}
    need(len(expected)==sum(e['probe'] not in nc for e in episodes),'duplicate manifest')
    seen = set()
    result = defaultdict(dict)
    for eid,strict in records:
        need(eid in expected and eid not in seen and type(strict) is bool,'invalid, duplicate or NC entry')
        seen.add(eid)
        e = expected[eid]
        table = result[e['probe']]
        t = e['task_uid']
        table[t] = table.get(t,0)+int(strict)
    need(seen==expected.keys(),'missing applicable trial')
    return dict(result)


def choose(matrix,train):
    # No held label is used here. All policies have identical denominators within a rule.
    need(train and matrix,'no calibration support')
    scores = {name:sum(row[t] for t in train) for name,row in matrix.items()}
    best = max(scores.values())
    return sorted(name for name,count in scores.items() if count==best),best


def evaluate(matrix,train,denoms,targets,test):
    winners,best = choose(matrix,train)
    scores = {name:sum(targets[name][t] for t in test) for name in winners}
    return dict(chosen=winners,calibration_n=sum(denoms[t] for t in train),best=best,hits=scores,
                expected=str(Fraction(sum(scores.values()),len(scores))))


def total(folds,rule,n):
    rows = [fold[rule] for fold in folds]
    expected = sum(Fraction(v['expected']) for v in rows)
    return dict(expected=str(expected),rate=str(expected/n),min=sum(min(v['hits'].values()) for v in rows),
                max=sum(max(v['hits'].values()) for v in rows),tied_folds=sum(len(v['chosen'])>1 for v in rows))


def comparison(folds,baseline,n):
    deltas = [Fraction(fold['condition']['expected'])-Fraction(fold[baseline]['expected']) for fold in folds]
    return dict(net=str(sum(deltas)),rate_delta=str(sum(deltas)/n),wins=sum(x>0 for x in deltas),
                draws=sum(x==0 for x in deltas),losses=sum(x<0 for x in deltas),
                changed_sets=sum(f['condition']['chosen']!=f[baseline]['chosen'] for f in folds))


def folds_for(unit,suites,sizes,matrices):
    """Each held suite excludes *all* its tasks from all three calibration sets, even clean-only ones."""
    need(unit in ('task','suite'),'unknown split')
    target = sizes['condition']
    groups = {t:(t if unit=='task' else s) for t,s in suites.items()}
    names = sorted({groups[t] for t in target})
    if len(names)<2:
        return dict(status='no_calibration_support',folds=None)
    folds = []
    for held in names:
        test = sorted(t for t in target if groups[t]==held)
        row = dict(held=held,test=test,n=sum(target[t] for t in test))
        for rule in RULES:
            train = sorted(t for t in sizes[rule] if groups[t]!=held)
            row[rule] = evaluate(matrices[rule],train,sizes[rule],matrices['condition'],test)
        folds.append(row)
    n = sum(target.values())
    need(n==sum(fold['n'] for fold in folds),'omitted target')
    return dict(status='evaluated',folds=folds,n=n,totals={k:total(folds,k,n) for k in RULES},
                versus={k:comparison(folds,k,n) for k in RULES[:2]})


def panel(suites,clean_n,target_n,clean,matched,target):
    need(clean.keys()>=matched.keys()==target.keys() and target_n and
         suites.keys()==clean_n.keys()>=target_n.keys(),'unmatched task or model rosters')
    eligible = sorted(target)
    result = dict(candidates=eligible,nc=sorted(set(clean)-set(target)),tasks=len(target_n),scheduled=sum(target_n.values()))
    if len(eligible)<2:
        return dict(result,status='insufficient_candidates',task=None,suite=None)
    sizes = dict(global_clean=clean_n,matched=target_n,condition=target_n)
    matrices = dict(global_clean={m:clean[m] for m in eligible},matched=matched,condition=target)
    for rule,counts in matrices.items():
        need(all(type(n) is int and n>0 for n in sizes[rule].values()),'invalid denominator')
        for row in counts.values():
            need(row.keys()==sizes[rule].keys() and all(type(x) is int and 0<=x<=sizes[rule][t]
                 for t,x in row.items()),'missing task or invalid hits')
    return dict(result,status='eligible',**{u:folds_for(u,suites,sizes,matrices) for u in ('task','suite')})


def analyze(episodes,policies,sources,pace=None,*,language=None):
    need(len(policies)>=2 and sources.keys()==policies.keys() and len(set(sources.values()))==len(policies),
         'need distinct policies and receipts')
    suites,denom = {},defaultdict(Counter)
    for e in episodes:
        t = e['task_uid']
        need(suites.setdefault(t,e['suite'])==e['suite'],'conflicting suite')
        denom[e['probe']][t] += 1
    need(len(suites)==20 and len(episodes)==560 and len(denom)==12 and
         all(set(d.values())=={5} for d in denom.values()),'not the full Core manifest')
    clean = {m:v['s0'] for m,v in policies.items()}
    if language is not None:
        need(language.keys()==policies.keys() and all(type(x) is bool for x in language.values()),
             'incomplete or non-boolean input declaration')
    blocked = {m for m in policies if language is not None and not language[m]}
    def admissible(counts,matched,target):
        if language is None:
            return panel(suites,denom['s0'],counts,clean,matched,target)
        def keep(table):
            return {m:v for m,v in table.items() if m not in blocked}
        result = panel(suites,denom['s0'],counts,keep(clean),keep(matched),keep(target))
        # Separate the two masks: a policy may fail both tests.
        result.update(nc=sorted(set(clean)-set(target)),missing_language=sorted(blocked))
        return result
    panels = {}
    for probe in sorted(set(denom)-{'s0'}):
        target = {m:v[probe] for m,v in policies.items() if probe in v}
        matched = {m:{t:clean[m][t] for t in denom[probe]} for m in target}
        panels[probe] = admissible(denom[probe],matched,target)
    if pace is not None:
        counts,lock,live = pace
        need(live.keys()==clean.keys() and sum(counts.values())==39 and len(counts)==8,'wrong Pace cohort')
        panels['Pace'] = admissible(counts,lock,live)
    report = dict(schema=SCHEMA,sources=sources,panels=panels)
    if language is not None:
        report.update(requires='language',language=language)
    return report


def local(paths,require_language=False):
    need(len(paths)>=2 and len({p.resolve() for p in paths})==len(paths),'need distinct run directories')
    sys.path.insert(0,str(BASE/'scripts'))
    import vla_diag_core_overlap as overlap
    episodes = overlap.manifest()
    overlap.index(episodes)
    policies,sources,flags = {},{},{}
    for path in paths:
        card,rows = overlap.verified(path)
        meta = overlap.from_verified(card,rows)
        identity = card['provenance']['adapter']['interface']
        name = identity['name']+'@'+identity['revision']
        need(name not in policies,'duplicate participant')
        sources[name] = meta['source_card']
        flags[name] = identity['uses_language']
        policies[name] = project(episodes,((r['episode_id'],r['score']['strict']) for r in rows),set(meta['nc']))
    return analyze(episodes,policies,sources,language=flags if require_language else None)


def text(report):
    lines = ['Each row is separate. Held outcomes: general Clean | matched Clean (Pace: Lockstep) | same condition.',
             'Exact expected hits, averaging over tied choices once per fold. W/D/L versus matched, by fold.']
    if report.get('requires')=='language':
        lines.append('Requires declared language input; this does not establish language following.')
    for name,p in report['panels'].items():
        for unit in ('task','suite'):
            x = p[unit]
            prefix = f"{name} / {unit} / {len(p['candidates'])} eligible: "
            if not x or x['status']!='evaluated':
                lines.append(prefix+(x or p)['status'])
                continue
            a = x['versus']['matched']
            lines.append(prefix+' | '.join(x['totals'][k]['expected'] for k in RULES)+
                         f" of {x['n']}; {a['wins']}/{a['draws']}/{a['losses']}")
    return '\n'.join(lines)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument('--core',nargs='+',type=Path,help='two or more complete Core self-check directories')
    source.add_argument('--example',action='store_true',help='recompute the public cohort from both verified releases')
    cli.add_argument('--text',action='store_true')
    cli.add_argument('--require-language',action='store_true',help='restrict every rule to language-consuming interfaces')
    args = cli.parse_args()
    if args.example:
        sys.path.insert(0,str(EXAMPLE))
        from recount421 import check
        report = check(require_language=args.require_language)
    else:
        report = local(args.core,args.require_language)
    print(text(report) if args.text else json.dumps(report,sort_keys=True,allow_nan=False))
