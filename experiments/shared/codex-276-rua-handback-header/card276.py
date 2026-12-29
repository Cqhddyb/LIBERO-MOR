"""Authenticate two new hand-back headers and the historical current-text column independently."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import benchmark276 as b
from benchmark276 import m, tree, need, MODES, ARMS
from exam276 import HERE, pin, encode

CONTRACT = '8bd04ef09b6627167b2612c9d8f5bc153467a031749ac4bc31bf9f89f23eee44'
GATE = 'eb75fb0f784eca0572715806b7eb87803d74af01aa85cbc812edbadd7ca548fa'
PINS = dict(dev='68919196440737d91eb2b1dc4f54518e39d8dade2d648cd697b15db86faebf1f',
            transfer='a1fe08243b13e319a26df73f5c05cf370e9889f50a49c20a0c8eda90991dd142')


def read(split):
    raw = gzip.decompress((HERE/(split+'.json.gz')).read_bytes())
    doc = json.loads(raw,object_pairs_hook=tree.strict_object)
    need(encode(doc)+b'\n'==raw and pin(doc)==PINS[split] and doc['split']==split,'changed worker ledger')
    return doc


def build(images=None):
    need(m.locked()==CONTRACT,'task contract changed')
    gate = m.e.skill.read(HERE/'gate.json')
    need(pin(gate)==GATE and m.host.gate(gate,m.worker.profile(),m.worker.GATE)==m.worker.GATE,'changed gate')
    if images is not None:
        m.parent.receipts(images)
    prior = {}
    answer_file = dict(contract=CONTRACT)
    usage,reference = {},{}
    for split in b.SPLITS:
        doc = read(split)
        answers = m.verify(doc,prior,images)
        prior.update(answers)
        need(len(answers)==m.plan()['checks'][split]['questions'],'incomplete call count')
        usage[split] = dict(new_calls=len(answers),input_tokens=sum(c['input_tokens'] for c in doc['calls']),
                            output_tokens=sum(c['tokens'] for c in doc['calls']),
                            model_ns=sum(c['local_ns'] for c in doc['calls']),
                            host_wait_ns=sum(r['wait_ns'] for r in doc['receipts']))
        reference[split] = b.panel(split,answers,archived=True)
        answer_file[split] = [dict(question=k,answer=r['current'] if arm=='current' else answers[k])
                              for r,arm,k,_ in b.visible(split,True)]
    # Check a published answer file through the external entry, which cannot fill in 275 answers.
    external = b.score(answer_file)
    for split,report in reference.items():
        ours = {k:v for k,v in report.items() if k not in ('worker_inputs','reused_275','historical_only')}
        need(dict(ours,worker_inputs=len(answer_file[split]),reused_275=0)==external[split],
             'standalone reader differs from archived joins')
    return dict(schema='handback-8b-v1',protocol=CONTRACT,preflight=GATE,source_275=m.SOURCE,ledgers=PINS,
                new_rollouts=0,pace=False,new_meter=usage,answers=pin(answer_file),score=reference),answer_file


def independent_check(card,submission):
    """Read original labels by actual leaf, not via the paired summary API."""
    bank = m.old.bank()
    for split in b.SPLITS:
        keys = {r['question']:r['answer'] for r in submission[split]}
        need(len(keys)==len(submission[split]),'duplicate')
        for mode in MODES:
            col = card['score'][split]['columns'][mode]
            cases = {arm:{} for arm in ARMS}
            for r,arm,k,_ in b.visible(split,True):
                if r['mode']!=mode: continue
                c = r['case']; h = r['hist']; action = keys[k]
                chosen = ('a' if h[0]=='PUDDING' else 'b')+('p' if h[1]=='PLATE' else 'r')
                leaf = bank.ends[c.init,chosen,c.fault,action] if action!='INVALID' else None
                verdict = leaf['physical']['outcomes'][c.goal]['process']['terminal']['strict'] if leaf else None
                cases[arm][c.key] = action,verdict
            for arm,rows in cases.items():
                result = col['arms'][arm]
                need(result['all']['strict']==tree.fraction(sum(v is True for _,v in rows.values()),len(rows)) and
                     result['all']['retry']==tree.fraction(sum(w=='RETRY' for w,_ in rows.values()),len(rows)),
                     'incorrect selected branch or action')
            for key,block in col['comparisons'].items():
                left,right = key.split('_to_')
                diff = Counter((v[1],cases[right][k][1]) for k,v in cases[left].items())
                need(block['all']['strict']==dict(preserved=diff[True,True],lost=diff[True,False],
                     gained=diff[False,True],both_failed=diff[False,False]),'incorrect paired changes')


def checked(write=False,archive=None):
    card,sub = build(tree.read_images(m.old.bank(),archive) if archive else None)
    independent_check(card,sub)
    for name,value in [('answers.json',sub),('card.json',card)]:
        if write: tree.save(HERE/name,value)
        need(m.e.skill.raw(HERE/name)==encode(value)+b'\n','changed public evidence')
    return card


def display():
    b.display(checked()['score'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--archive',type=Path)
    args = ap.parse_args()
    card = checked(args.write,args.archive)
    b.display(card['score'])
    print('hand-back card',pin(card))
