"""Independent token parity, dual choices, clocks, fixed policies, bounds and paired transitions."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-251-rua-anonymous-skill-choice'))
import independent251 as prev
from independent251 import check, pin, canonical, parent, ROLES, SCHEDULE

TWO = '4e8e41d156879f25b23a9eea3a43244361d583d50d35d0b4d446fcf359d9439d'
SINGLE = '59dfb89f2136e9518c493aa022def2fb199aaf15b26f9bf4aa6a4964450d087c'
TWO_DUAL = '40f4bc2c63524e287396fca9859dfa0a6857bbb45b8e9a604af1c01cb90dfcd9'
EIGHT_DUAL = 'f1a99386defd068349ddd06e8d14e44246091dac23dd8fea2e10b674c69cf0dd'
OUTPUT = '1efd58a1950f9cdb52080dbc9b124d235112d4f690a1f1fe72f966b2e071b608'
BINDINGS = ('A_is_left','A_is_right')


def read(path):
    b = path.read_bytes()
    return json.loads(gzip.decompress(b) if path.suffix=='.gz' else b)


def strict(rows,choices):
    return {i for i,(_,options,_) in enumerate(rows) if choices[i] is not None and options[choices[i]]['strict']}


def check_small(schedule):
    slim,ties,response = [],set(),{}
    for phase,name,stamp in [
        ('gate','gate.json','bfad7723fc6f72a6beabee29b235f1053a74adc7d5a9ff5ddbe6b4384f8f2c85'),
        ('pilot','pilot.json','dd82262fbbf4e593d1151aa2fbda5c31880bd77dc9ced18c1c80d2070f36d3fe'),
        ('rest','rest.json.gz','69cb5f375396a046dccbb241db8dc36eee4aadaa54e5cf235c0c89518d65345f')]:
        s = read(HERE/name)
        ref = read(prev.HERE/name)
        order = schedule.get(phase,[])
        check(pin(s)==stamp and pin(order)==s['order']==ref['order'])
        g = s['gate']
        check(pin(g['profile'])==TWO and g['ids']==ref['gate']['ids']==[32,33])
        for x,y in zip(g['checks'],ref['gate']['checks'],strict=True):
            check(x['token_digest']==y['token_digest'] and x['input_tokens']==y['input_tokens'])
            check(pin(dict(profile=g['profile'],ids=g['ids'],probe=dict(x,local_ns=0)))==
                  '94434488db3db950648da7f610469a6a31876a981fd3927a8865fde57062cb40')
        for key,item,peer in zip(order,s['calls'],ref['calls'],strict=True):
            w,v = item['worker'],peer['worker']
            check(w['question']==v['question']==key and key not in response)
            check(w['token_digest']==v['token_digest'] and w['input_tokens']==v['input_tokens'])
            check(0<w['local_ns']<=item['wait_ns'])
            a,b = w['logits']
            response[key] = 'AB'[int(b>a)]
            check(w['letter']==response[key] and w['tie']==(a==b))
            if a==b:
                ties.add(key)
            slim.append(dict(question=key,logits=w['logits'],local_ns=w['local_ns'],wait_ns=item['wait_ns']))
    submitted = dict(worker=TWO,schedule=SCHEDULE,schema='rua-two-controller-logits-v1',calls=slim)
    check(canonical(submitted)==canonical(read(HERE/'answers.json.gz')) and len(response)==1366)
    cost = dict(unique=len(response),wait_ns=sum(r['wait_ns'] for r in slim),local_ns=sum(r['local_ns'] for r in slim))
    actions = [{role:[int(response[x]=='B'),int(response[y]=='A')] for role,(x,y) in cell.items()}
               for cell in schedule['positions']]
    single = dict(schedule=SCHEDULE,worker=TWO,replies=pin(response),evidence=pin(submitted),choices=actions,
                  ties=sorted(ties),coverage=prev.answers(schedule)['coverage'],cost=cost)
    check(pin(single)==SINGLE and canonical(single)==canonical(read(HERE/'selection.json')))
    return single,slim


def compute_dual(schedule,single,calls,filename,expected):
    by_key = {r['question']:r for r in calls}
    def price(keys):
        items = [by_key[k] for k in set(keys)]
        return dict(logical=len(keys),unique=len(items),wait_ns=sum(x['wait_ns'] for x in items),
                    local_ns=sum(x['local_ns'] for x in items))
    costs,margins = {},[{} for _ in schedule['positions']]
    for role in ROLES:
        left,right = [],[]
        for row,q in zip(margins,schedule['positions'],strict=True):
            x,y = q[role]
            left.append(x)
            right.append(y)
            a,b = by_key[x]['logits']
            c,d = by_key[y]['logits']
            # Physical left is represented by A in x and B in y.
            l,r = a+d,b+c
            pick = int(r>l) if l!=r else None
            row[role] = dict(skill=(l-r)*.5,symbol=((a+c)-(b+d))*.5,choice=pick,identical=x==y)
        costs[role] = dict(A_is_left=price(left),A_is_right=price(right),both=price(left+right))
    total = price([q for p in schedule['positions'] for pair in p.values() for q in pair])
    dual = dict(schema='rua-opposite-binding-margin-v1',worker=single['worker'],schedule=SCHEDULE,
                selection=pin(single),total=total,costs=costs,rows=margins)
    check(pin(dual)==expected and canonical(dual)==canonical(read(HERE/filename)))
    return dual


def decision_counts(rows,decisions,identical):
    all_ids = set(range(len(rows)))
    chosen = {i for i in all_ids if decisions[i] is not None}
    missed = all_ids-chosen
    won = strict(rows,decisions)
    left,right = [{i for i,(_,pair,_) in enumerate(rows) if pair[j]['strict']} for j in (0,1)]
    def cases(ids):
        return dict(available=len(ids),hit=parent.rate(len(ids&chosen),len(ids&won)))
    return dict(n=len(rows),chosen=len(chosen),selected_right=decisions.count(1),strict=parent.rate(len(chosen),len(won)),
                coverage=parent.rate(len(rows),len(chosen)),abstained_identical=len(missed&identical),
                abstained_distinct=len(missed-identical),lower=len(won)+len(missed&left&right),
                upper=len(won)+len(missed&(left|right)),only_left=cases(left-right),only_right=cases(right-left),
                vs_always_left=len(won)-len(left&chosen),vs_always_right=len(won)-len(right&chosen))


def evaluate(rows,schedule,selection,dual):
    all_picks,totals,sides = {},{},{}
    for role in ROLES:
        both = [r[role] for r in dual['rows']]
        identical = {i for i,r in enumerate(both) if r['identical']}
        choices = {k:[a[role][i] for a in selection['choices']] for i,k in enumerate(BINDINGS)}
        choices['dual'] = [r['choice'] for r in both]
        all_picks[role] = choices
        totals[role] = {k:decision_counts(rows,v,identical) for k,v in choices.items()}
    for key in BINDINGS:
        votes = {r:all_picks[r][key] for r in ROLES}
        values = [(q,p,[votes[r][i] for r in ROLES]+[0,1]) for i,(q,p,_) in enumerate(rows)]
        card = parent.aggregate(values)
        for j,role in enumerate(ROLES):
            card['policies'][role]['vs_copy_rule'] = prev.compare(rows,[x[j] for _,_,x in rows],votes[role])
        card['matched_vs_misbound'] = prev.compare(rows,votes['misbound'],votes['matched'])
        sides[key] = card
    paired = {r:prev.consistency(rows,r,schedule['positions'],selection) for r in ROLES}
    report = dict(plan=parent.P,schedule=SCHEDULE,physical=parent.E,worker=selection['worker'],
                  selection=pin(selection),cost=selection['cost'],unique_ties=len(selection['ties']),
                  coverage=selection['coverage'],paired=paired,bindings=sides,baseline=parent.aggregate(rows))
    return dict(worker=selection['worker'],dual=pin(dual),selection=pin(selection),card=report,
                costs=dual['costs'],total=dual['total'],answers=totals),all_picks


def comparison(rows,a,b):
    both = {i for i in range(len(rows)) if a[i] is not None and b[i] is not None}
    w1,w2 = strict(rows,a)&both,strict(rows,b)&both
    missing = Counter((x is None,y is None) for x,y in zip(a,b,strict=True))
    return dict(common=len(both),old_only=missing[False,True],new_only=missing[True,False],
                neither_chose=missing[True,True],switched=sum(a[i]!=b[i] for i in both),
                gain=len(w2-w1),loss=len(w1-w2),both_pass=len(w1&w2),both_fail=len(both-w1-w2))


def rebuild():
    schedule = prev.load('schedule.json',SCHEDULE)
    card8 = prev.rebuild()
    check(pin(card8)==prev.OUTPUT and card8==prev.load('card.json',prev.OUTPUT))
    a,small = check_small(schedule)
    b = prev.answers(schedule)
    large = read(prev.HERE/'answers.json.gz')['calls']
    two = compute_dual(schedule,a,small,'dual2.json.gz',TWO_DUAL)
    eight = compute_dual(schedule,b,large,'dual8.json.gz',EIGHT_DUAL)
    plan = parent.load('plan.json',parent.P)
    ledger = parent.load('outcomes.json.gz',parent.E)['outcomes']
    rules = parent.load('choices.json',parent.C)
    rows = []
    for route,record in zip(plan['routes'],rules['routes'],strict=True):
        rows.extend(parent.determine(route['groups'],0,ledger,record['forward'])[0])
    old,x = evaluate(rows,schedule,a,two)
    new,y = evaluate(rows,schedule,b,eight)
    check(new['card']==card8)
    vs = {r:{v:comparison(rows,x[r][v],y[r][v]) for v in x[r]} for r in ROLES}
    return dict(schema='rua-compare-opposite-bindings-v1',plan=parent.P,schedule=SCHEDULE,physical=parent.E,
                workers=dict(old=old,new=new),new_vs_old=vs)


if __name__=='__main__':
    summary = rebuild()
    check(pin(summary)==OUTPUT and canonical(summary)==canonical(read(HERE/'card.json')))
    print('verified',pin(summary))
