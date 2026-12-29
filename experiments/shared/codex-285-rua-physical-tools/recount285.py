"""Independent check of every requested endpoint and replay-level choice using sets of physical ticks."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit285 as a
from audit285 import require,router


def oracle(refs,bank):
    table = {}
    for (slot,i,tool),record in bank.items():
        f = record['streams']['fingers']
        s = record['streams']['atoms']
        contacts = {k:{t for t,d in enumerate(v,1) if int(d)} for k,v in f.items()}
        free = set(range(1,561))-set.union(*contacts.values())
        hits = {k:{t for t,d in enumerate(v,1) if int(d)%2} for k,v in s.items()}
        for g in ('ap-bp','ap-br','ar-bp','ar-br'):
            x,y = g.split('-')
            clean = hits[x] & hits[y] & free
            complete = sorted(t for t in clean if t>=10 and set(range(t-9,t+1))<=clean)
            first = complete[0] if complete else None
            passed = 560 in complete
            follow = first is not None and first<=540
            other = set(contacts['white_yellow_mug_1'])
            if g=='ap-bp':
                other.update(contacts['basket_1'])
            if g=='ar-br':
                other.update(contacts['wooden_tray_1'])
            table.setdefault((slot,g,i),{})[tool] = dict(strict=passed,first_strict=first,followed=follow,
                strict20=set(range(first+1,first+21))<=clean if follow else None,lost=not passed if first else None,
                other_run3=any(t+1 in other and t+2 in other for t in other),
                supported=all(s[k][-10:]=='3'*10 for k in (x,y)),
                reversed_predicate=any(hits[k]&set(range(551,561)) for k in hits.keys()-{x,y}))
    require(table==a.physical.matrix(refs,bank),'event counter mismatch')
    return table


def verify_choices(refs,table,log,summary):
    scores = {c['question']:c['logits'] for c in log['calls']}
    for alias,tools in [('forward',('TT','TB','BT','BB')),('reversed',('BB','BT','TB','TT'))]:
        for view in ('real','gray'):
            out = summary['menus'][alias][view]
            by_case = Counter()
            split = shared = 0
            passing = Counter()
            for r in refs:
                g = r['goal']
                target = g[1::3].replace('p','T').replace('r','B')
                both = True
                for i,pair in enumerate(r['rgb']):
                    key = router.api.question(router.api.text(r['instruction'],alias),
                                              pair if view=='real' else [router.api.GRAY]*2)
                    v = scores[key]
                    choice = tools[v.index(max(v))] if v.count(max(v))==1 else None
                    options = table[r['slot'],g,i]
                    ideal = target if i==0 else target[::-1]
                    wins = {k for k,outcome in options.items() if outcome['strict']}
                    status = 'invalid' if choice is None else ('correct_' if choice==ideal else 'wrong_')+(
                             'success' if choice in wins else 'failure')
                    by_case.update([status])
                    by_case.update(n=1,strict=int(choice in wins),switch_rescue=int(ideal in wins and choice not in wins),
                                   any_tool_strict=int(bool(wins)),correct_tool_strict=int(ideal in wins))
                    both &= choice in wins
                    passing[r['slot']] += int(choice in wins)
                if target[0]==target[1]:
                    shared += int(both)
                else:
                    split += int(both)
            for k in ('n','correct_success','correct_failure','wrong_success','wrong_failure','invalid','strict',
                      'switch_rescue','any_tool_strict','correct_tool_strict'):
                require(by_case[k]==out['total'][k],'mismatch in '+k)
            require((split,shared)==tuple(out['pairs'][k]['both_strict'] for k in ('split','shared')) and
                    out['all_eight']==sum(n==8 for n in passing.values()),'different paired counts')


if __name__=='__main__':
    refs,bank = a.evidence()
    card = a.read(a.HERE/'card.json')
    table = oracle(refs,bank)
    for name,(_,part) in router.exam.panels().items():
        verify_choices(part,table,a.read(router.HERE/(name+'.json.gz')),card[name])
    print('independent physical checks:',len(table)*4,'event combinations and both sealed menus')
