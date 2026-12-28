"""Seal a complete six-order answer ledger before loading any future outcomes."""
import argparse
import gzip
import json

import exam235 as test
from exam235 import HERE, MODELS, PARTS, encode, need, pin, previous, read, save
import vla_diag_rua_order_balance as score


def old(model):
    if model=='2b':
        doc = previous.check()
        a = read(previous.HERE/'pilot.json')
        b = json.loads(gzip.decompress((previous.HERE/'rest.json.gz').read_bytes()))
    else:
        doc = previous.prior.check()
        a,b = previous.prior.load()
    need(pin(a)==doc['pilot'] and pin(b)==doc['rest'],'unbound old responses')
    return doc,a['rows']+b['rows']


def decisions(model):
    need(model in MODELS, 'unknown worker')
    if model=='8b':
        import gate235
        gate235.check()
    spec,qs,pins = test.frozen()
    before,rows = old(model)
    fresh = [test.load(model,part) for part in PARTS]
    need(all(sig==before['gate'] for _,sig in fresh), 'unstable gate across blocks')
    if model=='8b':
        for doc,sig in fresh:
            need(gate235.gate(doc['gate'])==sig, 'worker restart drift')
    added = [row for doc,_ in fresh for row in doc['rows']]
    manifest = previous.prior.roster()
    all_q = test.exam.frozen()[1] | qs
    need(all_q==score.register(manifest)[1] and len(all_q)==354,'different question bank')
    counts = score.tally(manifest,test.exam.packet_pins() | pins,rows+added)
    for i,word in enumerate(score.menu.WORDS):
        need(counts['decisions'][score.NAMES[i]]==before['actions']['decisions'][word.lower()+'_first'],
             'prior decisions changed')
    return dict(protocol=pin(spec),worker=model,old=pin(before),receipts=[pin(doc) for doc,_ in fresh],
                new_host_ns=sum(r['wait_ns'] for r in added),
                new_worker_ns=sum(c['local_ns'] for doc,_ in fresh for c in doc['calls']),
                new_questions=len(added),new_episodes=0,actions=counts)


def check(model,write=False):
    doc = decisions(model)
    path = HERE/f'{model}-actions.json'
    if write:
        save(path,doc)
    need(encode(doc)==encode(read(path)), 'changed actions')
    return doc


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('model',choices=MODELS)
    p.add_argument('--write',action='store_true')
    doc = check(**vars(p.parse_args()))
    print(pin(doc), {k:v for k,v in doc.items() if k!='actions'})
    print(json.dumps({k:v for k,v in doc['actions'].items() if k!='decisions'},sort_keys=True))
