"""Audit the interrupted phase. Only the 80 originally planned, provably unissued jobs can be launched.

This cannot close or replace the original phase. The rejected initial view stays missing.
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import cross420 as c
from cross420 import HERE,canonical,digest,h,need,read,save,sha,source

REJECTED = '68acaeb52cb2b367749c1a741f869c0042f0f6a6d46901563f5ae7392bcf0593'
BROKEN = 'kitchen-pooled'
CLOSED = ('main-pooled','main-routed','kitchen-routed')
NEW = (BROKEN,'living-pooled','living-routed')


def jobs(plan):
    return plan['registration']['jobs']


def partition(cat,original):
    old = original[BROKEN]
    q = jobs(old)[3]
    need((q['key'],q['pair'],q['side'])==(REJECTED,'400-06',1),'wrong rejection')
    a = old['actor']
    tail = h.freeze(cat,old['ids'][2:],a['upper'],a['skill'],a['config'],a['chunk'])
    need(tail['actor']==a and jobs(tail)==jobs(old)[4:] and tail['host']==old['host'],'reissued or changed keys')
    return {name:(tail if name==BROKEN else original[name]) for name in NEW}


def classify(plans,unissued):
    def roster(parts):
        return {j['key']:j for p in parts for j in jobs(p)}
    broken = jobs(plans['rest'][BROKEN])
    ended = roster(list(plans['pilot'].values())+[plans['rest'][k] for k in CLOSED])
    first = {j['key']:j for j in broken[:3]}
    later = roster(unissued.values())
    original = roster(plan for part in plans.values() for plan in part.values())
    need((len(ended),len(first),len(later),len(original))==(108,3,80,192) and
         ended|first|{REJECTED:broken[3]}|later==original and broken[3]['key']==REJECTED and
         [k for k in NEW if len(jobs(unissued[k]))!=(24 if k==BROKEN else 28)]==[], 'incorrect partition')
    return dict(sealed=sorted(ended),individual=[j['key'] for j in broken[:3]],
                rejected=REJECTED,unissued=sorted(later))


def partial(cat,plan,store):
    folder = store/('batch-'+digest(plan))
    need(read(folder/'plan.json')==plan and not any((folder/k).exists() for k in
         ('receipts.json','result.json','evidence.json')),'unexpected batch closure')
    fragments = []
    lookup = {s['id']:s for s in h.pairs.select(cat,plan['ids'])}
    for j in jobs(plan)[:3]:
        home = store/j['key']
        t = read(home/'trace.json')
        r = read(home/'measured.json')['record']
        tr = {k:v for k,v in t.items() if k not in ('replayed','replay_ns')}
        raw = (home/'applied.bin').read_bytes()
        need(r['binding']==j and read(home/'measured.json')==dict(record=r,trace=tr) and
             read(home/'issued.spent')==j['key'] and sha((home/'input.bddl').read_bytes())==j['bddl'] and
             sha(raw)==t['commands'] and [sha(raw[i:i+560]) for i in range(0,len(raw),560)]==
             [b['applied'] for b in t['blocks']] and read(home/'replay.spent')==dict(motion=t['replayed'],commands=t['commands']),
             'broken individual commitment')
        s = lookup[j['pair']]
        h.audit(s,plan['actor'],r,t)
        h.pairs.judge(s,j['side'],r['signals'])
        fragments.append(dict(record=r,trace=t))
    item = store/REJECTED
    need({x.name for x in item.iterdir()}=={'issued.spent','input.bddl'} and read(item/'issued.spent')==REJECTED and
         sha((item/'input.bddl').read_bytes())==jobs(plan)[3]['bddl'],'uncertain failed item')
    return fragments


def sealed(cat,plan,store):
    ev = read(store/('batch-'+digest(plan))/'evidence.json')
    rep = h.verify(cat,plan,digest(plan),ev,digest(ev))
    c.confirm(store,plan,ev,digest(rep))
    return ev


def audit(cat,fit,plans,root,store):
    c.resources(root,store)
    need(not (root/'suffix.spent').exists() and not (HERE/'rest.seal.json').exists() and
         not (HERE/'rest.json.gz').exists() and digest(read(root/'fit.json'))==c.FIT and
         digest(read(root/'design.json'))==c.DESIGN,'spent supplement, unexpected phase seal or wrong fit')
    for phase in c.PHASES:
        need(read(root/(phase+'.spent'))==read(HERE/(phase+'.release.json'))==c.permit(plans,phase),'wrong phase')
    c.check(cat,fit,plans,'pilot')
    for name in c.ARMS:
        c.validate_actor(root,fit,name)
    suffix = partition(cat,plans['rest'])
    ledger = classify(plans,suffix)
    for plan in suffix.values():
        c.fresh(plan,store)
    pilot = {k:sealed(cat,v,store) for k,v in plans['pilot'].items()}
    need(digest(pilot)==read(HERE/'pilot.seal.json')['evidence'],'wrong original store')
    closed = {k:digest(sealed(cat,plans['rest'][k],store)) for k in CLOSED}
    fragments = partial(cat,plans['rest'][BROKEN],store)
    snapshot = dict(fit=c.FIT,original=digest(c.permit(plans,'rest')),pilot=digest(pilot),closed=closed,
                    fragments=digest(fragments),ledger=ledger,script=source(Path(__file__)),
                    suffix={k:digest(plan) for k,plan in suffix.items()})
    return snapshot,suffix


def release(snapshot):
    return dict(audit=digest(snapshot),ordered_batches=[snapshot['suffix'][k] for k in NEW],
                first_issue_only=digest(snapshot['ledger']['unissued']),permanent_loss=REJECTED)


def issue(cat,fit,plans,root,store):
    from vla_diag_pair_runtime import dispatch
    snap,later = audit(cat,fit,plans,root,store)
    need(read(HERE/'interruption.json')==snap and read(HERE/'suffix.release.json')==release(snap),'unsigned suffix')
    save(root/'suffix.spent',release(snap))
    for name in NEW:
        plan = later[name]
        pin = snap['suffix'][name]
        c.resources(root,store)
        c.fresh(plan,store)
        h.check_plan(cat,plan,pin)
        need(jobs(plan)==jobs(plans['rest'][name])[(4 if name==BROKEN else 0):],'changed jobs')
        path = c.validate_actor(root,fit,name)
        dispatch(cat,plan,pin,store,path/'upper420.py',path/'motor420.py')
        c.validate_actor(root,fit,name)
        sealed(cat,plan,store)
        print('closed',name,len(jobs(plan)),flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('private',type=Path)
    cli.add_argument('store',type=Path)
    op = cli.add_mutually_exclusive_group()
    op.add_argument('--snapshot',action='store_true')
    op.add_argument('--issue',action='store_true')
    args = cli.parse_args()
    cat = h.catalog(args.archive)
    fit,plans = c.prepare(cat)
    if args.issue:
        issue(cat,fit,plans,args.private,args.store)
    else:
        snap,tail = audit(cat,fit,plans,args.private,args.store)
        if args.snapshot:
            save(HERE/'interruption.json',snap)
            save(HERE/'suffix.release.json',release(snap))
        need(read(HERE/'interruption.json')==snap and read(HERE/'suffix.release.json')==release(snap),'snapshot changed')
        print('snapshot',digest(snap),'release',digest(release(snap)),[len(jobs(tail[k])) for k in NEW])
