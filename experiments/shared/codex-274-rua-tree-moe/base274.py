"""Recount two archived supervisors without presenting any more model questions."""
from functools import lru_cache
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam274 as e
from exam274 import old,tree,skill,need,sha,pin
import card137
import vla_diag_rua_tree_panel as panel


def usage(doc):
    events = doc['calls']
    return dict(calls=len(events),local_ns=sum(r['local_ns'] for r in events),
                host_wait_ns=sum(r['wait_ns'] for r in doc['receipts']),
                input_tokens=sum(r['input_tokens'] for r in events),output_tokens=sum(r['tokens'] for r in events))


def recorded(part):
    events = [(q,d) for r in part for q,d in zip(r['queries'],r['row']['online']['decisions'],strict=True)]
    need(len(events)==4*len(part) and not any(d['reused'] for q,d in events),'unconfirmed original calls')
    return dict(calls=len(events),local_ns=sum(round(q['reply']['ms']*1e6) for q,d in events),
                host_wait_ns=sum(d['wait_ns'] for q,d in events),input_tokens=sum(q['input_tokens'] for q,d in events),
                output_tokens=sum(q['reply']['tokens'] for q,d in events))


@lru_cache(None)
def archived():
    legacy = card137.checked()
    bank = old.bank()
    need(bank.original()==legacy['archived'],'8B reference changed')
    data = tree.parents()[1]
    answers = {}
    for r in data:
        for q,d in zip(r['queries'],r['row']['online']['decisions'],strict=True):
            key = sha(bytes.fromhex(q['prompt']+''.join(d['rgb'])))
            choice = q['reply']['choice']
            need(answers.setdefault(key,choice)==choice,'non-deterministic archived decision')
    two = skill.read(old.HERE/'answers.json')
    eight = bank.transcript(answers)
    need(bank.score(two)==legacy['selected'] and bank.score(eight)==legacy['archived'],'archived answer drift')
    logs = skill.read(old.HERE/'receipts.json')
    meter = {s:{'8B':recorded(data[bounds]),'2B':usage(logs[s])} for s,bounds in panel.SPLITS.items()}
    return {'8B':eight,'2B':two},meter,legacy


def verify(report,meters):
    _,_,legacy = archived()
    for s in panel.SPLITS:
        peers = report[s]['peers']
        need(peers['8B']['selected']==legacy['archived'][s] and peers['2B']['selected']==legacy['selected'][s],
             'incorrect historical panel')
        for name,r in peers.items():
            count = r['decision_references'] if name=='8B' else sum(r['distinct_inputs'].values())
            need(meters[s][name]['calls']==count,'confusing original calls with distinct inputs')
        ref = legacy['comparison'][s]
        pair, = [z for z in report[s]['comparisons'] if (z['left'],z['right'])==('8B','2B')]
        need(pair['combined']['strict']==ref['paired_8b_to_2b']['strict'],'unmatched outcome deltas')
        for name,r in ref['matched_inputs'].items():
            match = pair['matched_inputs'][name]
            need(r['answers_8b_to_2b']==match['answers'] and all(match[k]==r[k] for k in
                 ('agree_when_legal','invalid_either','distinct_identical_inputs')),'mismatched shared stimuli')
    return report


def historical():
    submissions,meters,_ = archived()
    report = verify(panel.compare(old.bank(),submissions),meters)
    return dict(panel=report,meter=meters)


if __name__=='__main__':
    data = historical()
    panel.display(data['panel'])
    print('Archived only:',pin(data))
