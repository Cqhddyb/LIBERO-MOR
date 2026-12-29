"""Verify pinned model ledgers, then score the exact same answer format as an external supervisor."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import benchmark275 as bench
from benchmark275 import e, tree, pin, need, policy
from exam275 import HERE, encode

PROTOCOL = '5c4e7fd76529dc549c356692b1c2aeffbb5936388ea8c146912da0f13190a4e1'
GATE = '3ebec111df1c6976c44d1093ad4e734aac85180b463378e603d7c2392d1ac754'
LEDGERS = dict(dev='aa729080499218d3139e8f9c62cdaa5b1f366b5a71e8c8de91bf216a3db479f5',
               transfer='c391e96878cce53636e00d11617e48aa5e702a2f4ac030d1c7c57e8f27653213')


def ledger(split):
    raw = gzip.decompress((HERE/(split+'.json.gz')).read_bytes())
    data = json.loads(raw,object_pairs_hook=tree.strict_object)
    need(encode(data)+b'\n'==raw and pin(data)==LEDGERS[split] and data['split']==split,'changed split')
    return data


def charge(data,rows):
    calls = {c['question']:c for c in data['calls']}
    meters = {r['question']:r['wait_ns'] for r in data['receipts']}
    def total(keys):
        # Each key paid only once for a stateless worker. Per-arm costs are not additive.
        keys = set(keys)
        chosen = [calls[k] for k in keys]
        return dict(distinct=len(keys),by_stage=dict(Counter(str(c['stage']) for c in chosen)),
                    input_tokens=sum(c['input_tokens'] for c in chosen),
                    output_tokens=sum(c['tokens'] for c in chosen),
                    model_ns=sum(c['local_ns'] for c in chosen),host_wait_ns=sum(meters[k] for k in keys))
    groups = {m:[r for r in rows if r['mode']==m] for m in policy.MODES}
    keys = {m:{k for r in g for k in r['refs']} for m,g in groups.items()}
    need(set(calls)==set(meters)==set().union(*keys.values()),'unattributed meter')
    return dict(actual=total(calls),
                projections={m:dict(**total(keys[m]),references=sum(len(r['refs']) for r in g),
                    projected_user_questions=sum(r['first']=='ASK' for r in g),
                    supplied_without_asking=sum(r['mode']=='supplied' for r in g)) for m,g in groups.items()},
                common_ambiguous_supplied=len(keys['ambiguous']&keys['supplied']))


def receipts(images=None):
    need(e.locked()==PROTOCOL,'changed task contract')
    gate = e.skill.read(HERE/'gate.json')
    need(pin(gate)==GATE and e.host.gate(gate,e.worker.profile(),e.worker.GATE)==e.worker.GATE,
         'different preflight gate')
    prior = {}
    submission = dict(protocol=PROTOCOL)
    costs = {}
    for s in bench.SPLITS:
        data = ledger(s)
        answers = e.verify(data,prior,images)
        rows = e.transcript(s,answers)
        costs[s] = charge(data,rows)
        submission[s] = [dict(question=k,answer=v) for k,v in answers.items()]
        prior.update(answers)
    return submission,costs


def build(images=None):
    sub,costs = receipts(images)
    score = bench.score(sub)
    for s in bench.SPLITS:
        need(score[s]['unique_inputs']==costs[s]['actual']['distinct'],'unaccounted question')
        for m,c in score[s]['columns'].items():
            p = costs[s]['projections'][m]
            need(c['decision_references']==p['references'] and c['standalone_unique_inputs']==p['distinct'],
                 'incorrect charge projection')
    return dict(schema='tree40-ask-8b-recount-v1',ledgers=LEDGERS,gate=GATE,answer_file=pin(sub),
                prior_pickup_calls=0,usage=costs,score=score),sub


def checked(write=False,archive=None):
    values = build(tree.read_images(e.old.bank(),archive) if archive else None)
    for name,data in zip(('card.json','answers.json'),values,strict=True):
        p = HERE/name
        if write:
            tree.save(p,data)
        need(e.skill.raw(p)==encode(data)+b'\n','changed public artifact: '+name)
    return values[0]


def display():
    bench.display(checked()['score'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path)
    ap.add_argument('--write',action='store_true')
    args = ap.parse_args()
    card = checked(args.write,args.archive)
    bench.display(card['score'])
    print('8B after a fixed pickup | card',pin(card))
