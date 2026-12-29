"""Compare selectors on the same pairs, preserving abstentions and displaying skill imbalance."""
from collections import Counter

from vla_diag_rua_binding import ROLES, digest, freeze, need, single
from vla_diag_rua_transfer import rate, check_evidence

VIEWS = (*single.BINDINGS,'dual')


def validate(pairs,choices):
    need(pairs and len(pairs)==len(choices),'wrong panel length')
    for options,c in zip(pairs,choices,strict=True):
        need(len(options)==2 and all(type(t) is bool for t in options) and
             (c is None or type(c) is int and c in (0,1)),'invalid outcome or choice')


def summary(pairs,choices,identical):
    validate(pairs,choices)
    need(len(identical)==len(pairs) and all(type(x) is bool for x in identical),'packet parity')
    decided = [(p,c) for p,c in zip(pairs,choices,strict=True) if c is not None]
    abstain = [p for p,c in zip(pairs,choices,strict=True) if c is None]
    wins = rate(p[c] for p,c in decided)
    repeated = sum(b and c is None for b,c in zip(identical,choices,strict=True))
    def one(w):
        return dict(available=sum(p[w] and not p[1-w] for p in pairs),
                    hit=rate(c==w for p,c in decided if p[w] and not p[1-w]))
    return dict(n=len(pairs),chosen=len(decided),selected_right=sum(c for _,c in decided),
                strict=wins,coverage=rate(c is not None for c in choices),
                abstained_identical=repeated,abstained_distinct=len(abstain)-repeated,
                lower=wins['yes']+sum(map(all,abstain)),upper=wins['yes']+sum(map(any,abstain)),
                only_left=one(0),only_right=one(1),
                vs_always_left=wins['yes']-sum(p[0] for p,_ in decided),
                vs_always_right=wins['yes']-sum(p[1] for p,_ in decided))


def compare(pairs,old,new):
    validate(pairs,old)
    validate(pairs,new)
    match = [(p,a,b) for p,a,b in zip(pairs,old,new,strict=True) if a is not None and b is not None]
    coverage = Counter((a is None,b is None) for a,b in zip(old,new,strict=True))
    win = Counter((p[a],p[b]) for p,a,b in match)
    return dict(common=len(match),old_only=coverage[False,True],new_only=coverage[True,False],
                neither_chose=coverage[True,True],switched=sum(a!=b for _,a,b in match),
                gain=win[False,True],loss=win[True,False],both_pass=win[True,True],both_fail=win[False,False])


def submission(plan,pin,manifest,schedule,worker,evidence,selected,locked,dual,dual_pin,ledger,receipt):
    need(digest(dual)==dual_pin==digest(freeze(manifest,schedule,worker,evidence)) and
         dual['selection']==locked,'changed paired decisions')
    complete = single.score(plan,pin,manifest,schedule,worker,evidence,selected,locked,ledger,receipt)
    votes = {}
    for name in ROLES:
        votes[name] = {v:[r[name][i] for r in selected['choices']] for i,v in enumerate(single.BINDINGS)}
        votes[name]['dual'] = [r[name]['choice'] for r in dual['rows']]
    return dict(worker=worker,dual=dual_pin,selection=locked,card=complete,costs=dual['costs'],total=dual['total']),votes


def score(plan,pin,manifest,schedule,ledger,receipt,old,new):
    """Each input is (worker, evidence, frozen selections, pin, dual selections, pin)."""
    need(old[0]!=new[0],'expected different workers')
    table = check_evidence(plan,pin,ledger,receipt)
    pairs = [[table[k]['strict'] for k in ks] for route in plan['routes'] for g in route['groups']
             for ks in g['starts'][1]['keys']]
    outputs = {}
    actions = {}
    for tag,inputs in [('old',old),('new',new)]:
        info,actions[tag] = submission(plan,pin,manifest,schedule,*inputs,ledger,receipt)
        outputs[tag] = info
        info['answers'] = {}
        for role in ROLES:
            same = [x[role][0]==x[role][1] for x in manifest['positions']]
            info['answers'][role] = {v:summary(pairs,actions[tag][role][v],same) for v in VIEWS}
            for v in single.BINDINGS:
                need(info['answers'][role][v]['strict']==info['card']['bindings'][v]['policies'][role]['strict'],
                     'inconsistent single-call score')
    need(outputs['old']['card']['baseline']==outputs['new']['card']['baseline'],'inconsistent physical options')
    contrast = {role:{v:compare(pairs,actions['old'][role][v],actions['new'][role][v]) for v in VIEWS} for role in ROLES}
    return dict(schema='rua-compare-opposite-bindings-v1',plan=pin,schedule=schedule,physical=receipt,
                workers=outputs,new_vs_old=contrast)
