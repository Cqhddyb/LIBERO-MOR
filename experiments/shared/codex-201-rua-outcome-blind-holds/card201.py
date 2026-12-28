"""Recount adjudicated placements before and after a direct hold. Never impute a device rejection."""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
import json
from pathlib import Path

import resume201 as resume
import interruption201 as stop
from resume201 import p, read, save, encode, sha, need, run
from plan201 import HERE, anchor, old, source


@lru_cache(None)
def initial():
    # The stratification labels are not endpoint success. Re-read the original physical windows.
    out = {}
    for name,mod in [('tbd',source.tbd),('molmo',source.molmo)]:
        selected = {m['slot']:i for i,m in enumerate(p.locked()[0]['anchors']) if m['source']==name}
        card = read(mod.HERE/'card.json',source.PINS[name])
        for s in range(-1,8):
            rows = (read(mod.HERE/'pilot.json') if s<0 else
                    json.loads(gzip.decompress((mod.HERE/f'shard{s}.json.gz').read_bytes())))
            need(sha(encode(rows))==card['bindings'][str(s)],'changed initial measurements')
            for slot,d in zip(mod.slots(s),rows,strict=True):
                if slot not in selected:
                    continue
                i = selected[slot]
                mod.check(slot,d)
                m,r = anchor(i),d['result']
                x = r['physical']
                need(i not in out and r['key']==m['parent'] and sha(encode(x))==r['replay']==m['receipt'] and
                     source.verdict(m['goal'],x)==m['initial'],'wrong original verdict')
                out[i] = measure(x,m['goal'],280)
    need(set(out)==set(range(136)),'missing source')
    return out


def measure(x,goal,horizon):
    end = x['endpoint']
    term = x['process']['terminal']
    window = end['window'][source.ATOMS.index(goal)]
    need(term['horizon']==horizon and len(window)==10 and set(window)<=set('0123'),'wrong horizon or verdict')
    contact = bool(term['terminal_contact_steps'])
    strict = set(window)<=set('13') and not contact
    result = dict(strict=strict,supported=strict and window=='3'*10)
    if horizon==280:
        need(term['strict'] is strict and (not strict or term['strict_first'] is not None),'wrong original success')
        result['first_strict'] = term['strict_first']
    else:
        # A reused dual-goal receipt must be judged on the specified single target.
        need(horizon==560 and old.outcome(x,goal)==result,'different suffix verdict')
    return dict(result,window=window,contact=contact)


def rejected():
    return sorted(i for i,_ in (*resume.STOPS.values(),*resume.TAIL_STOPS.values()))


def withheld():
    """Device exclusions at the time of the original immutable transfer grant."""
    return sorted({j for i in rejected() for j in (i,i^1)})


def screened_out():
    """Final pair exclusions; never rewrite the earlier transfer grant."""
    return sorted(set(withheld())|set(stop.EXCLUDED))


def load():
    parts = {-1:read(HERE/'pilot.json')}
    parts[7] = read(HERE/'stop7.json')
    paths = {}
    for s in range(p.SHARDS):
        if s==7:
            continue
        if s in resume.STOPS:
            name = 'remainder' if s in resume.TAIL_STOPS else 'tail'
        else:
            name = 'shard'
        paths[HERE/f'{name}{s}.json.gz'] = s
    expected = set(paths)|{HERE/f'interrupted{s}.json.gz' for s in resume.STOPS}|{
        HERE/f'interrupted_tail{s}.json.gz' for s in resume.TAIL_STOPS}
    need(set(HERE.glob('*.json.gz'))<=expected,'unregistered or replacement shard')
    for f,s in paths.items():
        if f.exists():
            parts[s] = resume.part(f)
    return parts


def unpack(parts):
    need(set(parts)<=set(range(-1,p.SHARDS)) and -1 in parts and sha(encode(parts[-1]))==resume.PILOT,
         'unregistered evidence or changed pilot')
    out,bindings = {},{}
    def accept(name,ids,docs):
        need(len(ids)==len(docs),'incomplete shard')
        bindings[name] = sha(encode(docs))
        for i,d in zip(ids,docs,strict=True):
            need(i not in out and d['ticket']==p.ticket(i),'unmatched ticket')
            if i not in rejected():
                p.check(i,d)
            out[i] = d
    for s in range(-1,p.SHARDS):
        ids = p.slots(s)
        if s in resume.STOPS:
            before,remaining = resume.cut(s)
            accept(f'interrupted{s}',ids[:len(before)],before)
            ids = remaining
        if s in resume.TAIL_STOPS:
            before,remaining = resume.tail_cut(s)
            accept(f'interrupted_tail{s}',ids[:len(before)],before)
            ids = remaining
        if s==7 and s in parts:
            rows = stop.verify(parts[s])
            accept('interrupted7',ids[:len(rows)],rows)
        elif s in parts:
            accept(str(s),ids,parts[s])
    need(sorted(i for i,d in out.items() if d['exclusive_at_end'] is not True)==rejected(),'quarantine changed')
    return out,bindings


def boundary(i,d):
    """Recover exactly one trial and the packet binding. No image generation or policy calls."""
    m = anchor(i)
    j,z = m['prior_return'],m['prior_hold']
    need(i not in screened_out() and (d is None)==(j is not None),'withheld return or duplicated trial')
    if j is not None:
        rows = p.crossover.previous()
        motion = rows[2*j]
        rgb = old.locked()[0]['anchors'][j]['rgb']
        first = rows[2*j+1]['wire']['queries'][0]['input']
        need(first==p.crossover.anchor(j)[0]['first_input'],'inconsistent old inputs')
        status = 'prior_return'
    else:
        flags = p.check(i,d)
        rgb,first = d['rgb'],d['first_input']
        motion = d if z is None else old.existing()[z]
        status = 'new_hold' if z is None else 'prior_hold'
        need(flags==old.outcome(motion['physical'],m['goal']),'changed hold verdict')
    # 196's original ticket includes the joint goal; keep it and map to the single-target host key.
    expected = old.controls.p.ticket(z) if z is not None else old.ticket(2*j) if j is not None else p.ticket(i)
    need(motion['prefix']==m['prefix'] and motion['ticket']==expected and
         motion['replay']==sha(encode(motion['physical'])),'wrong hold or prefix')
    after = measure(motion['physical'],m['goal'],560)
    return dict(status=status,original_ticket=expected['key'],motion=motion['replay'],parent=m['receipt'],rgb=rgb,first_input=first,
                before=initial()[i],after=after)


def strata(ids):
    groups = {'all':list(ids)}
    for i in ids:
        m = anchor(i)
        labels = [anchor(j)['initial'] for j in (i&~1,i|1)]
        for key in ('source','room','goal','initial'):
            groups.setdefault(key+':'+m[key],[]).append(i)
        groups.setdefault('pair:'+':'.join(labels),[]).append(i)
        if m['prior_return'] is None:
            groups.setdefault('outside_prior_crossover',[]).append(i)
    return groups


def summarize(rows):
    result = dict(returns=len(rows),ever_strict_before=sum(r['before']['first_strict'] is not None for r in rows))
    for metric in ('strict','supported'):
        cells = Counter((r['before'][metric],r['after'][metric]) for r in rows)
        result[metric] = dict(retained=cells[True,True],lost=cells[True,False],gained=cells[False,True],
                              neither=cells[False,False],before=sum(r['before'][metric] for r in rows),
                              after=sum(r['after'][metric] for r in rows))
    return result


def collect(parts, *, readbacks=None):
    plan,pin = p.locked()
    need(pin==run.PLAN,'unexpected roster')
    import clocks201
    docs,bindings = unpack(parts)
    routes = clocks201.check_routes(parts,bindings,{} if readbacks is None else readbacks)
    excluded = screened_out() if 7 in parts else withheld()
    ledger,ok = {},{}
    for i,m in enumerate(plan['anchors']):
        d = docs.get(i)
        if i in excluded:
            status = 'not_issued_mate' if d is None else ('rejected_device' if i in rejected() else 'withheld_mate')
            ledger[str(i)] = dict(status=stop.EXCLUDED.get(i,status),receipt=sha(encode(d)) if d else None)
        elif d is not None or m['prior_return'] is not None:
            ok[i] = ledger[str(i)] = boundary(i,d)
    need(len({r['motion'] for r in ok.values()})==len(ok),'duplicate motion')
    missing = sorted(set(range(136))-set(ok)-set(excluded))
    clocks = clocks201.split(docs,ok,routes)
    doc = dict(routes=routes,schema='rua-outcome-independent-hold-audit-v1',roster=pin,assignment=plan['assignment'],
               scheduled_starts=68,scheduled_returns=136,bindings=bindings,quarantine=rejected(),withheld=excluded,
               new_physical=sum('physical' in r for r in docs.values()),views_only=sum('prior_motion' in r for r in docs.values()),
               verified_returns=len(ok),pending=missing,ledger=ledger,full_score=None,sensitivity=None)
    if missing:
        return doc
    need(all(i^1 in ok for i in ok) and len({anchor(i)['reset'] for i in ok})==len(ok)//2 and
         len(ok)+len(excluded)==136,'unpaired or duplicated start')
    groups = strata(list(ok))
    doc['sensitivity'] = dict(starts=len(ok)//2,returns=len(ok),
        status=dict(Counter(r['status'] for r in ok.values())),
        scores={k:summarize([ok[i] for i in ids]) for k,ids in groups.items()},
        new_clocks=clocks)
    return doc


def check(write=False,archive=None,previous=None):
    import clocks201
    result = collect(load(),readbacks=clocks201.receipts())
    target = HERE/'screened.json'
    need(not (HERE/'card.json').exists() and (archive is None)==(previous is None),'unexpected full result or archive')
    if archive is not None:
        for key,d in result['ledger'].items():
            i = int(key)
            if i in result['withheld']:
                continue
            j = anchor(i)['prior_return']
            f = archive/f'{i}.rgb' if j is None else previous/f'{j}.rgb'
            p.images.images(f.read_bytes(),d)
    if result['pending']:
        need(not write and not target.exists(),'cannot publish a partial analysis')
        return result
    if write:
        need(archive is not None,'verify private bytes before sealing')
        save(target,result)
    need(encode(read(target))==encode(result),'changed hold audit')
    return result


def display(doc):
    print('201 | planned',doc['scheduled_returns'],'| usable',doc['verified_returns'],'| pending',len(doc['pending']),
          '| withheld',doc['withheld'],'| full score withheld')
    if doc['sensitivity']:
        print('complete pairs',doc['sensitivity']['starts'],doc['sensitivity']['scores']['all'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path)
    ap.add_argument('--previous',type=Path)
    ap.add_argument('--write',action='store_true')
    doc = check(**vars(ap.parse_args()))
    display(doc)
    if not doc['pending']:
        print(sha(encode(doc)))
