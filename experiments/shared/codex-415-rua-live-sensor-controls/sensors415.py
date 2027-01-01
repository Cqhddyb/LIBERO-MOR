"""Cross sensor evidence after a real decision. No new action, no regenerated original input."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent/'codex-413-rua-live-takeover'
sys.path.insert(0,str(LIVE))
import live413 as a
from live413 import (h, prev, branch, MODEL, GATE, peer, need, digest, canonical, sha, source, read, save, stats)

VERSION = 'progress-input-interventions-v1'
REF = 'fde44eba7d86b084d179bdcc56714b1172ca921f8f74b104ed11cf8f20273222'
MODES = ('gray','missing','crossed')
GRAY = bytes([127])*a.SIZE
BLACKOUT = [sha(GRAY)]*3
authorize = prev.authorize


def variant(q,other,mode):
    ob = q['observation']
    text = q['text']
    images = ob['images']
    need(q['instruction']==other['instruction'] and q['stalled']==other['stalled'] and mode in MODES,
         'unpaired input')
    if mode=='gray':
        images = BLACKOUT
    elif mode=='missing':
        token = f"{abs(ob['dx_um'])/1000:.3f} mm"
        need(text.count(token)==1, 'ambiguous telemetry')
        text = text.replace(token,'unavailable')
    else:
        text = a.prompt(q['instruction'],other['observation']['dx_um'],q['stalled'])
        need(text!=q['text'],'same reading')
    return dict(mode=mode,text=text,images=images,header=sha(peer.wire.header(text,images)),
                decision=ob['packets'][1])


def images(folder):
    """Private 413 two-packet files, indexed by the current packet. Never send an ID."""
    frames = {}
    for phase in a.ORDER:
        for unit in (folder/phase/'actor'/'spool').iterdir():
            pair = (unit/'input').read_bytes()
            n = len(pair)//2
            before,now = pair[:n],pair[n:]
            size = a.SIZE
            need(unit.name==sha(now) and unit.name not in frames and n>size*2+36,'archived observation drift')
            frames[unit.name] = [before[-2*size-36:-size-36],now[-2*size-36:-size-36],now[-size-36:-36]]
    need(len(frames)==32,'missing live decisions')
    return frames


def packet(job,frames):
    data = [GRAY]*3 if job['mode']=='gray' else frames[job['decision']]
    need(list(map(sha,data))==job['images'],'wrong observation')
    return peer.wire.packet(job['text'],data)


def group(jobs):
    distinct = {}
    for j in jobs:
        header = j['header']
        if header in distinct:
            old = distinct[header]
            need(old['mode']==j['mode']=='gray' and old['images']==j['images']==BLACKOUT and
                 old['text']==j['text'],'not an identical gray duplicate')
        else:
            distinct[header] = j
    return sorted(distinct.values(),key=lambda x:digest([VERSION,x['header']]))


def design(archive,folder=None):
    live = a.locked(archive)
    rows = [r for p in a.ORDER for r in a.check(live,p)['rows']]
    need(digest(a.summarize(rows))==REF, 'different original evidence')
    _,plan,book,queries = live
    history = [k for groups in plan['batches'].values() for arm in groups.values() for k in arm['calls']]
    lookup = {k['decision']:queries[k['control']] for k in history}
    if folder:
        frames = images(folder)
        references = {r['packet'] for r in history}
        for phase in a.ORDER:
            for cond in a.ORDER[phase]:
                for k in plan['batches'][phase][cond]['calls']:
                    d = k['decision']
                    raw = (folder/phase/'actor'/'spool'/d/'input').read_bytes()
                    original,three = a.unpack(raw,lookup[d])
                    need(three==frames[d] and sha(original)==k['packet'] and sha(original) in references,
                         'not the original live frames')
    else:
        saved = read(HERE/'plan.json')['registration']
    jobs,subjects = [],[]
    for r in rows:
        p,s,c = r['pair'],r['side'],r['condition']
        real = book[p,s,c]
        q = lookup[real['observation']['packets'][1]]
        other = lookup[book[p,s,'clean' if c=='stall' else 'stall']['observation']['packets'][1]]
        variants = [variant(q,other,k) for k in MODES]
        jobs.extend(variants)
        subjects.append(dict(row=real,prior=r['takeover'],stalled=q['stalled'],
                             mapping={j['mode']:j['header'] for j in variants}))
    jobs = group(jobs)
    history.extend(read(a.ORIGINAL/'plan.json')['registration']+read(a.REVERSED/'plan.json')['registration'])
    history.extend(read(MODEL/'turns.json')+sum(read(prev.OTHER/'plan.json')['phases'].values(),[]))
    reg = []
    for i,j in enumerate(jobs):
        value = sha(packet(j,frames)) if folder else saved[i]['packet']
        reg.append(dict(header=j['header'],packet=value,key=digest([prev.q.VERSION,GATE,value])))
    for name in ('header','packet','key'):
        keys = {k[name] for k in reg}
        need(64<len(keys)==len(jobs)<=96 and all(map(h.valid,keys)) and
             not keys&{r[name] for r in history if name in r}, 'missing or repeated '+name)
    actor = {k:plan['config'][k] for k in ('media','protocol','gate')}
    spec = dict(version=VERSION,actor=actor,source=source(Path(__file__)),prior=REF,subjects=digest(subjects),
                jobs=digest(jobs),registration=reg,counts=dict(Counter(j['mode'] for j in jobs)))
    return spec,subjects,jobs


def locked(archive,folder=None):
    spec,subjects,jobs = design(archive,folder)
    need(canonical(spec)==canonical(read(HERE/'plan.json')), 'sensor panel drift')
    return spec,subjects,jobs


def compare(subjects,responses):
    rows = [s['row'] for s in subjects]
    keys = [(r['pair'],r['side'],r['condition']) for r in rows]
    starts = {p for p,_,_ in keys}
    wanted = {(p,i,c) for p in starts for i in (0,1) for c in a.SKILLS}
    required = {h for s in subjects for h in s['mapping'].values()}
    need(starts and set(keys)==wanted and len(keys)==len(wanted) and set(responses)==required and
         all(type(v) is bool for v in responses.values()),'missing, duplicated or unpaired choice')
    def stats_for(mode):
        choices = [s['prior'] if mode=='live' else responses[s['mapping'][mode]]==s['stalled'] for s in subjects]
        correct = {k:b==(k[2]=='stall') for k,b in zip(keys,choices,strict=True)}
        paired = {(p,i):all(correct[p,i,c] for c in a.SKILLS) for p in starts for i in (0,1)}
        return dict(physical=branch.choose(rows,choices),correct=sum(correct.values()),
                    changed=sum(s['prior']!=b for s,b in zip(subjects,choices,strict=True)),
                    paired=sum(paired.values()),starts=sum(paired[p,0] and paired[p,1] for p in starts),
                    by_statement={name:sum(correct[k] for k,s in zip(keys,subjects) if s['stalled']==b)
                                  for b,name in ((True,'stalled'),(False,'progress'))},takeover=choices)
    reports = {m:stats_for(m) for m in ('live',*MODES)}
    return dict(modes=reports,follow_swapped=sum(b==(c=='clean') for b,(_,_,c) in
                                                zip(reports['crossed']['takeover'],keys,strict=True)),
                decisions=len(rows),requests=2*len(starts),starts=len(starts),keys=[list(k) for k in keys])


def measured(spec,subjects,jobs,turns):
    fixture = read(MODEL/'gate.json')
    answers = {}
    for j,k,t in zip(jobs,spec['registration'],turns,strict=True):
        value = peer.src.check_turn(t,j['text'],j['images'],'feedback',fixture)
        need(j['header']==t['header']==k['header'] and t['packet']==k['packet'] and k['header'] not in answers,
             'wrong or repeated response')
        answers[k['header']] = value
    result = compare(subjects,answers)
    ledger = dict(plan=digest(spec),answers=answers)
    timings = {m:stats([t['wait_ns'] for j,t in zip(jobs,turns) if j['mode']==m]) for m in MODES}
    return ledger,dict(card=result,turns=digest(turns),ledger=digest(ledger),wait=timings,
                       new_calls=len(turns),new_rollouts=0,online_pace=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',type=Path)
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--release')
    mode.add_argument('--verify',action='store_true')
    opt = cli.parse_args()
    if opt.freeze:
        spec,subjects,jobs = design(opt.archive,opt.freeze)
        save(HERE/'plan.json',spec)
    else:
        spec,subjects,jobs = locked(opt.archive)
    if opt.release:
        save(HERE/'release.json',authorize(spec,opt.release))
    if opt.verify:
        release = read(HERE/'release.json')
        need(release==authorize(spec,release['issuer']), 'different release')
        ledger,result = measured(spec,subjects,jobs,read(HERE/'turns.json'))
        need(canonical(ledger)==canonical(read(HERE/'ledger.json')) and canonical(result)==canonical(read(HERE/'summary.json')),
             'result drift')
        print(digest(result),result['card']['follow_swapped'],
              {m:(v['correct'],v['paired'],v['changed']) for m,v in result['card']['modes'].items()})
    else:
        print(digest(spec),len(jobs),spec['counts'])
