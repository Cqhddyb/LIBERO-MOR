"""Reconcile all registered continuations. Never fill in missing returns or score the original 68 starts."""
import argparse
from pathlib import Path

import plan202 as panel
from plan202 import HERE, NAMES, PROFILES, api, encode, holds, need, p, read, save, sha
from card197 import clock_totals


def load(pin):
    """One public pilot with both controllers, then one canonical file per controller/shard."""
    pilot = read(HERE/'pilot.json')
    need(api.valid(pin) and sha(encode(pilot))==pin and set(pilot)==set(NAMES),'both pilots must be pinned')
    parts = {(arm,-1):docs for arm,docs in pilot.items()}
    paths = {HERE/f'{arm}{s}.json.gz':(arm,s) for arm in NAMES for s in range(panel.SHARDS) if panel.slots(arm,s)}
    need(set(HERE.glob('*.json.gz'))<=paths.keys(),'unknown or replacement shard')
    for f,key in paths.items():
        if f.exists():
            parts[key] = holds.resume.part(f)
    return parts


def unpack(roster,parts):
    fresh = {(job['index'],job['controller']) for job in roster['jobs'] if job['reuse'] is None}
    need(all((arm,-1) in parts for arm in NAMES),'incomplete pilot')
    bindings,docs = {},{}
    for (arm,s),ds in sorted(parts.items()):
        ids = panel.slots(arm,s)
        need(ids and type(ds) is list and len(ds)==len(ids),'partial or empty shard')
        bindings[f'{arm}:{s}'] = sha(encode(ds))
        for slot,d in zip(ids,ds,strict=True):
            key = (slot//2,arm)
            need(key in fresh and key not in docs and d['ticket']==panel.ticket(slot),'changed or reused ticket')
            flags = panel.check(slot,d)
            docs[key] = d,flags
    need(len({d['replay'] for d,_ in docs.values()})==len(docs),'repeated retry receipt')
    return docs,bindings,sorted(fresh-docs.keys())


def hold_motion(i,receipt,new):
    m = p.anchor(i)
    if m['prior_return'] is not None:
        doc = panel.prior()[m['prior_return']]['hold']
    elif m['prior_hold'] is not None:
        doc = panel.old.existing()[m['prior_hold']]
    else:
        doc = new[i]
    need(doc['replay']==receipt['motion'] and doc['ticket']['key']==receipt['original_ticket'] and
         doc['prefix']==m['prefix'] and ('clock' in doc)==(m['prior_hold'] is None),'changed hold or clock source')
    return doc


def pack(i,receipt,new,docs):
    """Reused holds keep the 196 ticket in the ledger. The portable plan uses the single-goal alias."""
    m = p.anchor(i)
    row,_ = panel.entry(i,receipt)
    old_id = m['prior_return']
    records = {'hold':hold_motion(i,receipt,new)}
    for arm in NAMES:
        if old_id is not None:
            need((i,arm) not in docs,'attempt to replace a historical branch')
            records[arm] = panel.prior()[old_id][arm]
        else:
            records[arm] = docs[i,arm][0]
    evidence,clocks,ledger = [],{},{}
    for arm,d in records.items():
        x = d['physical']
        result = holds.measure(x,m['goal'],560)
        need(sha(encode(x))==d['replay'] and d['prefix']==row['prefix'],'changed replay or history')
        first,calls = None,0
        if arm=='hold':
            need(result==receipt['after'],'changed hold judgment')
        else:
            q = d['wire']['queries']
            first,calls = q[0]['input'],len(q)
            need(d['ticket']['key']==row[arm] and first==row['first_input'] and d['rgb']==receipt['rgb'] and
                 d['exclusive_at_end'] is True,'changed sensor packet, device or policy')
            if old_id is None:
                need(all(docs[i,arm][1][k] is result[k] for k in api.METRICS),'independent retry verdict differs')
        evidence.append(dict(key=row[arm],parent=row['parent'],prefix=d['prefix'],motion=d['replay'],arm=arm,
                             tick=280,horizon=560,hz=20,skill=PROFILES.get(arm),first_input=first,calls=calls,
                             window=result['window'],contact=result['contact']))
        ledger[arm] = dict(original=d['ticket']['key'],motion=d['replay'],receipt=sha(encode(d)))
        if 'clock' in d:
            c = d['clock']['full']
            need(c['complete_calls']==calls and c['ticks']==560 and 0<=c['blocked_s']<c['wall_s'],'unmatched clock')
            clocks[arm] = c
    return evidence,clocks,ledger


def summarize(plan,pin,starts,rows,ids,clocks):
    """Pair only complete two-source strata. A source-only slice must never acquire a paired interval."""
    need(panel.starts(ids)==starts and api.register_starts(plan,starts)==pin,'mispaired starts')
    out = api.results(plan,api.digest(plan),rows)
    parents = {i:p.anchor(i)['receipt'] for i in ids}
    need(set(parents.values())==out.keys()==clocks.keys(),'wrong clock or start coverage')
    groups = {}
    for key,group in holds.strata(ids).items():
        members = {parents[i] for i in group}
        complete = all(i^1 in group for i in group)
        if complete:
            selected = dict(plan,anchors=[a for a in plan['anchors'] if a['parent'] in members])
            pairs = [s for s in starts if s['a'] in members]
            evidence = [r for r in rows if r['parent'] in members]
            binding = api.register_starts(selected,pairs)
            need(key!='all' or binding==pin,'changed global pairing')
            result = api.paired_score(selected,binding,pairs,evidence)
        else:
            result = api.score({parents[i]:out[parents[i]] for i in group})
        groups[key] = result
    totals = {}
    for word in (*api.ARMS,'same','switch'):
        by_source = {}
        for i,k in parents.items():
            from_history = p.anchor(i)['prior_return'] is not None
            arm = api.resolve(out[k],word)
            if arm not in clocks[k]:
                need(arm=='hold' and p.anchor(i)['prior_hold'] is not None,'missing clock')
                continue
            key = 'historical' if from_history else 'new'
            by_source.setdefault(key,[]).append(clocks[k][arm])
        samples = [x for v in by_source.values() for x in v]
        totals[word] = dict(available=clock_totals(samples),absent=len(ids)-len(samples),
                            by_collection={k:clock_totals(v) for k,v in by_source.items()})
        recorded = totals[word]['available']
        need(recorded['complete_calls']==groups['all']['strict']['policies'][word]['skill_calls'],
             'concrete and relative call counts disagree')
    return dict(starts=len(starts),returns=len(out),by_return=out,scores=groups,recorded_clocks=totals,
                evidence=api.digest(rows))


def collect(parts):
    registered,marker = panel.locked()
    screen = holds.check()
    roster,plan,starts,questions = panel.assemble(screen)
    need(encode(registered)==encode(roster) and marker==sha(encode(roster)),'changed plan or screening')
    docs,bindings,pending = unpack(roster,parts)
    doc = dict(schema='rua-matched-retry-audit-v1',roster=marker,screen=roster['screen'],prior=roster['prior'],
               paired_pin=roster['paired_pin'],question_pin=roster['question_pin'],bindings=bindings,
               scheduled_starts=68,scheduled_returns=136,withheld=roster['withheld'],full_score=None,
               new_receipts=len(docs),pending=[list(k) for k in pending],sensitivity=None)
    if pending:
        return doc,None
    new,_ = holds.unpack(holds.load())
    ids = [i for i in range(136) if i not in roster['withheld']]
    ledger,clocks,rows = {},{},[]
    for i in ids:
        receipt = screen['ledger'][str(i)]
        evidence,clocks[receipt['parent']],ledger[str(i)] = pack(i,receipt,new,docs)
        rows.extend(evidence)
    doc['ledger'] = ledger
    doc['sensitivity'] = summarize(plan,roster['paired_pin'],starts,rows,ids,clocks)
    return doc,dict(plan=plan,starts=starts,branches=rows,questions=questions)


def check(pilot=None,write=False,export=None):
    target = HERE/'screened.json'
    need(not (HERE/'card.json').exists(),'no full-panel score')
    if not (HERE/'plan.json').exists():
        need(not write and export is None and pilot is None and not target.exists() and
             not (HERE/'pilot.json').exists() and not list(HERE.glob('*.json.gz')), 'unexpected pre-freeze evidence')
        return dict(status='not_frozen',full_score=None,sensitivity=None)
    doc,data = collect(load(pilot))
    if data is None:
        need(not write and export is None and not target.exists(),'incomplete continuations')
        return doc
    if write:
        save(target,doc)
    need(encode(read(target))==encode(doc),'changed analysis')
    if export is not None:
        export.mkdir(parents=True)
        for name,payload in data.items():
            save(export/(name+'.json'),payload)
    return doc


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot',help='independently stored SHA-256 of both canonical pilot arrays together')
    parser.add_argument('--write',action='store_true')
    parser.add_argument('--export',type=Path)
    doc = check(**vars(parser.parse_args()))
    print('202 | full score withheld |',doc.get('status','verified new receipts: '+str(doc.get('new_receipts'))))
    if doc['sensitivity']:
        print(sha(encode(doc)),doc['sensitivity']['scores']['all']['strict']['paired'])
