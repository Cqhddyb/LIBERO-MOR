"""Seal upper decisions first. No 202 retry evidence, success labels or policy inference here."""
import argparse
import gzip

import exam237 as e
from exam237 import HERE, PARTS, api, encode, need, pin, read, save


def panel(manifest, packets, rows, calls, reused):
    keys = set(api.register(manifest)[1])
    need(keys and keys<=packets.keys() and keys<=rows.keys() and keys<=calls.keys(), 'missing decision')
    selected = sorted(keys)
    for k in selected:
        r,c = rows[k],calls[k]
        need(r['question']==c['question']==k and r['answer']==c['answer'] and
             r['packet']==c['packet']==packets[k] and type(c['local_ns']) is int and
             type(r['wait_ns']) is int and 0<c['local_ns']<=r['wait_ns'], 'unpaired decision or worker clock')
    card = api.tally(manifest,{k:packets[k] for k in selected},[rows[k] for k in selected])
    def cost(group):
        return dict(questions=len(group),host_ns=sum(rows[k]['wait_ns'] for k in group),
                    worker_ns=sum(calls[k]['local_ns'] for k in group))
    fresh,old = cost(keys-reused),cost(keys&reused)
    need(fresh['host_ns']+old['host_ns']==card['recorded_wait_ns'], 'question billing mismatch')
    return dict(new=fresh, historical=old, actions=card)


def subset(manifest, ids, historical):
    rows = manifest['returns']
    need(len(rows)==len(set(ids))==len(ids) and len(ids)%2==0 and ids==sorted(ids) and
         all((i^1)==ids[j^1] for j,i in enumerate(ids)) and historical<=set(ids) and
         all(i^1 in historical for i in historical), 'not whole starts')
    keep = [r for i,r in zip(ids,rows,strict=True) if i not in historical]
    need(keep, 'no remaining start')
    return dict(schema=manifest['schema'],returns=keep)


def decisions():
    spec,qs,packets = e.frozen()
    marker,ids,manifest = e.material()
    old = e.prior()
    reused = set(spec['reuse'])
    need(spec['crossover']==marker and spec['prior']==old['evidence'] and
         reused==packets.keys() & old['answers'].keys() and qs.keys()==packets.keys()-reused and
         all(old['packets'][k]==packets[k] for k in reused), 'wrong question source')
    rows = {k:old['answers'][k] for k in reused}
    calls = {k:old['calls'][k] for k in reused}
    bindings = {}
    for part in PARTS:
        doc,bindings[part] = e.load(part)
        for row,call in zip(doc['rows'],doc['calls'],strict=True):
            k = row['question']
            need(k in qs and k not in rows, 'duplicate reply or reissued old packet')
            rows[k],calls[k] = row,call
    need(rows.keys()==calls.keys()==packets.keys()==api.register(manifest)[1].keys(), 'unexpected question')
    historical = {i for i in ids if e.pairs.p.anchor(i)['prior_return'] is not None}
    need(len(historical)==12, 'changed overlapping starts')
    reduced = subset(manifest,ids,historical)
    return dict(schema='rua-237-sealed-routes-v1',plan=pin(spec),prior=spec['prior'],receipts=bindings,
                scheduled_starts=68,screened_starts=len(ids)//2,overlapping_slots=sorted(historical),
                full_score=None,new_physical_trials=0,screened=panel(manifest,packets,rows,calls,reused),
                outside_prior=panel(reduced,packets,rows,calls,reused))


def check(write=False):
    doc = decisions()
    dest = HERE/'actions.json.gz'
    raw = encode(doc)+b'\n'
    if write:
        with dest.open('xb') as f:
            f.write(gzip.compress(raw,mtime=0))
    need(raw==gzip.decompress(dest.read_bytes()), 'changed sealed decision ledger')
    return doc


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    report = check(ap.parse_args().write)
    print('237 | choices only |',pin(report))
    for part in ('screened','outside_prior'):
        d = report[part]
        print(part,d['new'],d['historical'])
        print({k:v for k,v in d['actions'].items() if k!='decisions'})
