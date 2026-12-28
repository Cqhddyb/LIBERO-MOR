"""Only join independently sealed answers. No success labels, retries or network access."""
import argparse

import actions243 as large
from actions243 import HERE, PARTS, e, exam, small, need, pin, encode, read
import vla_diag_rua_matched_choices as paired


def answers(module,archived):
    spec,_,packets = module.frozen()
    answers = {k:archived[k] for k in spec['reuse']}
    for part in PARTS:
        for row in module.load(part)[0]['rows']:
            key = row['question']
            need(key not in answers,'duplicate answer')
            answers[key] = row
    need(answers.keys()==packets.keys(),'unexpected keys')
    return answers


def report():
    # This file is registered separately, after both individual ledgers have been sealed.
    locks = read(HERE/'bindings.json')
    left,right = small.check(),large.check()
    spec,_,wires = exam.frozen()
    need(locks==dict(left=pin(left),right=pin(right),packets=pin(wires)) and locks['packets']==spec['packets']
         and left['plan']==spec['parent'] and right['plan']==pin(spec) and
         left['overlapping_slots']==right['overlapping_slots'], 'unexpected decision source')
    banks = (answers(e,e.prior()['answers']),answers(exam,exam.prior()[0]))
    marker,ids,full = e.material()
    need(marker==spec['crossover'] and len(ids)==126 and len(left['overlapping_slots'])==12,'different cohort')
    fresh = small.subset(full,ids,set(left['overlapping_slots']))
    doc = dict(schema='rua-243-matched-decisions-v1',bindings=locks,scheduled_starts=68,
               full_score=None,new_physical_trials=0)
    for label,m in [('screened',full),('outside_prior',fresh)]:
        key,qs,_ = paired.panel.register(m)
        packets = {k:wires[k] for k in qs}
        card = paired.compare(m,key,packets,*([bank[k] for k in qs] for bank in banks))
        clocks = {}
        for side,ledger in [('left',left),('right',right)]:
            section = ledger[label]
            a = section['actions']
            need(a['pin']==key and a['questions']==card['unique_packets'] and a['physical_score'] is None
                 and all(card[side][f]==a[f] for f in card[side]), 'different population or accounting')
            clocks[side] = {k:section[k] for k in ('new','historical')}
            for metric in ('fixed_action','fixed_position','fallback'):
                count = a['fallbacks'] if metric=='fallback' else sum(a['observed'][metric].values())
                need(count==card[metric]['both']+card[metric][side+'_only'], 'marginal mismatch')
        doc[label] = dict(starts=card['returns']//2,clocks=clocks,choices=card)
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    args = ap.parse_args()
    result = report()
    path = HERE/'comparison.json'
    if args.write:
        e.save(path,result)
    need(encode(read(path))==encode(result),'changed paired report')
    print('Choices only',pin(result))
    for k in ('screened','outside_prior'):
        a = result[k]['choices']
        print(k,a['fixed_action'],a['fallback'],a['menus'][paired.panel.RULE])
