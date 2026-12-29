"""Second pass: read selected actions and leaf labels directly; never query an agent."""
from collections import Counter,defaultdict
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card275 as reader
from card275 import e, tree, policy, need, bench


def audit(split,score,answers):
    bank = e.old.bank()
    used = set()
    rows = {}
    def decision(c,h,clear,resolved):
        _,key,_,_ = policy.message(bank,c,h,clear,resolved)
        used.add(key)
        return answers[key]
    for c in policy.cases(split):
        item = e.picks()[bank.question(c,[])[0]]
        for mode in policy.MODES:
            h = [item]
            clear = mode=='clear'
            first = None if mode=='supplied' else decision(c,h,clear,False)
            resolved = first in (None,'ASK')
            h.append(decision(c,h,clear,True) if resolved else first)
            # This reader is only for the sealed real-weight, all-valid records.
            for _ in range(2):
                h.append(decision(c,h,clear,resolved))
            need('INVALID' not in h,'incomplete historical record')
            chosen = {'PUDDING':'a','CHEESE':'b'}[item]+{'PLATE':'p','BASKET':'r'}[h[1]]
            leaf = bank.ends[c.init,chosen,c.fault,h[2]]
            outcome = leaf['physical']['outcomes'][c.goal]
            t = outcome['process']['terminal']
            rows[mode,c.init,c.item,c.switch,c.fault] = dict(first=first,words=h,strict=t['strict'],
                strict20=t['strict20'],placed=chosen[1]==c.goal[1],pickup=chosen[0]==c.goal[0],
                low=outcome['process']['quality']['tolerant'],done=h[3]=='DONE')
    need(used==set(answers) and len(used)==score['unique_inputs'],'different unique calls')
    for mode,col in score['columns'].items():
        selected = [v for k,v in rows.items() if k[0]==mode]
        need(len(selected)==col['registered'],'missing condition')
        clean = [v for v in selected if v['pickup']]
        total = lambda k:sum(v[k] for v in selected)
        need(total('strict')==col['combined']['verified_strict_per_registered']['n'] and
             total('low')==col['low_impact_per_registered']['n'] and total('pickup')==col['correct_pick']['n'] and
             total('placed')==2*col['placement']['n'] and
             sum(v['strict'] for v in clean)==col['given_correct_pickup']['verified_per_registered']['n'],
             'wrong physical or routing numerator')
        q = col['combined']['declaration']
        need(q['false_done_among_done']==tree.fraction(sum(v['done'] and not v['strict'] for v in selected),total('done'))
             and q['failed_if_positive']==tree.fraction(sum(not v['done'] and v['strict'] for v in selected),total('strict')),
             'incorrect declarations')
        groups = defaultdict(list)
        for k,v in rows.items():
            if k[0]==mode: groups[k[1:3]].append(v)
        for field,name in [('strict','all_four'),('strict20','all_four_strict20')]:
            n = sum(all(v[field] is True for v in g) for g in groups.values())
            d = sum(all(v[field] is not None for v in g) for g in groups.values())
            need(col[name]['verified_per_registered']==tree.fraction(n,len(groups)) and
                 col[name]['given_observed']==tree.fraction(n,d),'changed joint denominator')
    opportunities = [(rows['ambiguous',i,o,False,False],rows['clear',i,o,False,False],rows['clear',i,o,True,False])
                     for i,o in groups]
    q = score['questions']
    need(q['selective']==tree.fraction(sum(a['first']=='ASK' and b['first']!='ASK' and c['first']!='ASK'
         for a,b,c in opportunities),len(groups)),'selection is not paired')
    for name,diff in score['contrasts'].items():
        a,b = name.split('_to_')
        for label,arm in [('all',None),('normal',False),('blocked',True)]:
            diffset = Counter((v['strict'],rows[(b,*k[1:])]['strict']) for k,v in rows.items()
                              if k[0]==a and (arm is None or k[-1]==arm))
            need(diff[label]['strict']==dict(lost=diffset[True,False],gained=diffset[False,True],
                 preserved=diffset[True,True],both_failed=diffset[False,False]),'incorrect strict changes')
    return rows


def check(card):
    sub = e.skill.read(e.HERE/'answers.json')
    for split in bench.SPLITS:
        answers = {r['question']:r['answer'] for r in sub[split]}
        need(len(answers)==len(sub[split]),'duplicate question')
        audit(split,card['score'][split],answers)


if __name__=='__main__':
    card = reader.checked()
    check(card)
    print('Independent decision/leaf join: dev and transfer matched.')
