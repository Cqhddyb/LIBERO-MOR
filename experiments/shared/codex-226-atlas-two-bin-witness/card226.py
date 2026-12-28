"""Audit paired robot controls; export only starts with a physical witness in both directions."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

import run226 as run
from run226 import HERE, encode, gate, need, plan, read, save, sha

PILOT = '4e380f022f8885eced670aba571742ed7d5e542cd2cf33473df527d33777eb07'
REST = '519bae5ace07ff2e1b6e3932df2e2f50defade75f150db1050bcc5c03fb04141'


def evidence():
    early = read(HERE/'pilot.json')
    need(len(early)==4 and sha(encode(early))==PILOT,'pilot drift')
    tail = HERE/'rest.json.gz'
    if not tail.exists():
        need(REST is None,'missing body of evidence')
        return early
    raw = gzip.decompress(tail.read_bytes())
    docs = json.loads(raw)
    need(type(docs) is list and len(docs)==116 and raw==encode(docs)+b'\n' and sha(encode(docs))==REST,
         'missing or changed receipt')
    return early+docs


def summarize(jobs,flags,indices):
    fields = ('both_gripped','both_lifted','both_carried','supported','strict','reversed_predicate',
              'other_run3','tolerant','followed','lost','strict20','witnessed')
    rows = [flags[i] for i in indices]
    need(all((v['strict20'] is not None)==v['followed'] and (v['lost'] is not None)==(v['first_strict'] is not None)
             for v in rows),'opportunity accounting')
    return dict(n=len(rows),ever_strict=sum(v['first_strict'] is not None for v in rows),
                semantics=len({jobs[i]['semantic'] for i in indices}),
                witnessed_semantics=len({jobs[i]['semantic'] for i in indices if flags[i]['witnessed']}),
                **{k:sum(v[k] is True for v in rows) for k in fields})


def pairs(jobs,flags):
    """Keep a graph pair intact. Count cross-surface semantics only once."""
    need(len(jobs)==len(flags)==120,'incomplete paired panel')
    good = [i for i,v in enumerate(flags) if v['witnessed']]
    slots,by_surface,matched = [],defaultdict(Counter),defaultdict(dict)
    for i in range(0,len(jobs),2):
        a,b = jobs[i:i+2]
        s = gate.scene(a['slot'])
        need(a['scene']==s.id==b['scene'] and a['slot']==b['slot'] and a['trace']==b['trace'] and
             a['admission']==b['admission'] and (a['goal'],b['goal'])==plan.bins.BRANCHES,'mispairing')
        n = int(i in good)+int(i+1 in good)
        by_surface[s.arena][n]+=1
        need(s.arena not in matched[s.a,s.b],'duplicate entity pair')
        matched[s.a,s.b][s.arena] = n
        if n==2:
            slots.append(a['slot'])
    common = [part for part in matched.values() if len(part)==2]
    need(len(common)==15 and len(matched)==45 and len(by_surface)==2,'surface coverage drift')
    keep = [i for i,j in enumerate(jobs) if j['slot'] in slots]
    total = sum(by_surface.values(),Counter())
    def distribution(c):
        return dict(neither=c[0],one=c[1],both=c[2])
    return dict(graphs=distribution(total),by_surface={k:distribution(v) for k,v in by_surface.items()},
                shared_entity_pairs=len(common),both_surfaces=sum(sum(part.values())==4 for part in common),
                accepted_slots=slots,balanced_requests=len(keep),
                balanced_semantics=len({jobs[i]['semantic'] for i in keep}),
                witnessed_indices=good,unconfirmed=[i for i in range(len(jobs)) if i not in good])


def aggregate(docs):
    jobs,pin = plan.locked()
    need(len(docs) in (4,120) and sha(encode(docs[:4]))==PILOT,'incomplete or altered pilot')
    flags = [run.inspect(i,row) for i,row in enumerate(docs)]
    need(len({r['physical']['states'] for r in docs})==len(docs),'duplicate trajectory')
    card = dict(schema='atlas-two-bin-control-v1',plan=pin,pilot=PILOT,registered=len(jobs),
                controls=len(docs),ticks=560*len(docs),cpu_replay_ticks=560*len(docs),
                new_graphs=0,new_policy_trials=0,summary=None,verdicts=sha(encode(flags)),receipts=sha(encode(docs)))
    if len(docs)<len(jobs):
        return card
    need(sha(encode(docs[4:]))==REST,'wrong remainder')
    result = pairs(jobs,flags)
    result['all'] = summarize(jobs,flags,range(120))
    result['outside_pilot'] = summarize(jobs,flags,range(4,120))
    result['directions'] = {k:summarize(jobs,flags,range(offset,120,2))
                             for offset,k in enumerate(plan.bins.BRANCHES)}
    need(result['balanced_requests']==2*result['graphs']['both'] and
         len(result['witnessed_indices'])==result['balanced_requests']+result['graphs']['one'] and
         result['balanced_requests']-result['balanced_semantics']==2*result['both_surfaces'],'inconsistent overlap')
    card['summary'] = result
    return card


def export(out,doc):
    """Evaluator only. Do not provide the roster, BDDL, privileged starts or witnesses to a policy."""
    need(doc['summary'] is not None and encode(doc)==encode(aggregate(evidence())),'unverified export')
    out.mkdir(parents=True,exist_ok=False)
    entries = []
    for i,item in enumerate(plan.source.admitted()):
        if item['slot'] not in doc['summary']['accepted_slots']:
            continue
        sub = out/item['scene']
        plan.bins.export(item['scene'],sub)
        save(sub/'admission.json',item)
        for idx in (2*i,2*i+1):
            job = run.job(idx)
            folder = sub/job['goal']
            meta = read(folder/'request.json')
            need(idx in doc['summary']['witnessed_indices'] and job['scene']==item['scene'] and
                 meta['request_id']==job['request'] and meta['semantic_id']==job['semantic'] and
                 sha((folder/'episode.bddl').read_bytes())==job['bddl'] and sha(encode(item))==job['admission'],
                 'wrong export')
            entries.append(dict(index=idx,scene=job['scene'],goal=job['goal'],request=job['request'],
                                admission=job['admission'],witness=job['key']))
    need(len(entries)==doc['summary']['balanced_requests'],'missing request')
    manifest = dict(schema='atlas-two-bin-balanced-v1',card=sha(encode(doc)),entries=entries)
    save(out/'index.json',manifest)
    return sha(encode(manifest))


def check(write=False,out=None):
    doc = aggregate(evidence())
    f = HERE/'card.json'
    if doc['summary'] is None:
        need(not f.exists() and not write and out is None,'partial export')
        return doc
    if write:
        save(f,doc)
    need(encode(doc)==encode(read(f)),'card drift')
    if out is not None:
        print('index',export(out,doc))
    return doc


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--write',action='store_true')
    result = check(**vars(parser.parse_args()))
    print(sha(encode(result)))
    print(json.dumps(result,sort_keys=True,indent=2))
