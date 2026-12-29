"""Standalone source-slot reconstruction from the baseline and the new physical receipts."""
from collections import Counter
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'codex-252-rua-learned-command-fidelity'
sys.path.insert(0,str(BASE))
import independent252 as prev
from independent252 import check,parse,canonical,fingerprint

PLAN = '636d3612ab8213d8711108377727fcbb0bd5ab0b6a6ac8086bc845af525bb3c3'
PILOT = '5997f9641c8f64da31e662906eb0d5e9a89b5242b98845d52f709de0dcba446c'
REST = 'e0d52b7389ff844b30be18852fa2b5b4cc8f72a540d917dcec7836036b47dbad'


def get(folder,stem):
    p = folder/(stem+'.json.gz')
    check(p.is_file() and not p.is_symlink(),'missing receipt')
    return parse(gzip.decompress(p.read_bytes()))


def tally(items):
    n = len(items)
    reached = sum(s!='never' for x,s in items)
    kept = sum(x['strict'] for x,s in items)
    denom = sum(s in ('passed','failed') for x,s in items)
    return dict(n=n,strict=kept,ever=reached,lost=reached-kept,late=sum(s=='late' for x,s in items),
                strict20={'n':sum(s=='passed' for x,s in items),'d':denom} if denom else None,
                lost_after_pass=sum(not x['strict'] for x,s in items if s=='passed'),
                other_run3=sum(x['other_run3'] for x,s in items),tolerant=sum(x['tolerant'] for x,s in items))


def contrast(group):
    left = [prev.rebuild(a) for a,b,t in group]
    right = [prev.rebuild(b) for a,b,t in group]
    tick = {i:row[2] for i,row in enumerate(group)}
    first = {i:a['physical']['process']['terminal']['strict_first'] for i,(a,b,t) in enumerate(group)}
    ever = {i for i,x in first.items() if x is not None}
    reached = {i for i in ever if tick[i] is not None and first[i]<=tick[i]}
    pairs = {}
    for label in ('tolerant','strict'):
        a = {i for i,(x,s) in enumerate(left) if x[label]}
        b = {i for i,(x,s) in enumerate(right) if x[label]}
        pairs[label] = dict(neither=len(group)-len(a|b),kept=len(a&b),lost=len(a-b),gained=len(b-a))
    return dict(before=tally(left),after=tally(right),pairs=pairs,original_ever_ending_strict=len(ever&b),
                saved_from_reached_prefix=len((b-a)&reached),original_loss_but_not_reached_at_return=len(((b-a)&ever)-reached),
                new_from_never=len(b-ever),lost_if_returned_before_first=len((a-b)-reached))


def rebuild():
    prev.complete(BASE)
    check({x.name for x in HERE.glob('*.json.gz')}=={'pilot.json.gz','rest.json.gz','plan.json.gz'},'incomplete')
    plan,lead,rest = [get(HERE,k) for k in ('plan','pilot','rest')]
    check(fingerprint(plan)==PLAN and fingerprint(lead)==PILOT and fingerprint(rest)==REST,'unsealed')
    names = ['control','pilot']+['shard%d'%k for k in range(6)]
    base = {r['ticket']['slot']:r for n in names for r in get(BASE,n) if r['ticket']['mode']=='f32'}
    paths = {(r['slot'],r['mode']):r for r in plan['paths']}
    rows = {r['ticket']['key']:r for r in lead+rest}
    check(len(base)==len(rows)==len(lead+rest)==126 and len(paths)==252 and len(lead)==4 and
          list(rows)==plan['order'],'bad joins')
    per = {}
    for side,src in enumerate(('tbd','molmo')):
        slots = [k for k in sorted(base) if k%2==side]
        timing = Counter()
        for k in slots:
            x = paths[k,'command']['trigger']
            y = base[k]['physical']['process']['terminal']['strict_first']
            check(y==paths[k,'privileged']['trigger'],'wrong judge tick')
            if x is not None and y is not None:
                timing['same_tick' if x==y else ('strict_first' if y<x else 'opening_first')] += 1
            else:
                timing[{(True,True):'neither',(True,False):'strict_only',(False,True):'opening_only'}[x is None,y is None]] += 1
        arms = {}
        for mode in ('command','privileged'):
            trials,actual,ends = [],[],[]
            for k in slots:
                a = base[k]
                p = paths[k,mode]
                t = p['trigger']
                check(p['parent']==a['ticket']['parent'] and p['source']==src,'slot mismatch')
                if t is None or t==280:
                    check(p['reuse']==a['replay'] and p['commands']==a['physical']['commands_sha256'],'bad reuse')
                    trials.append((a,a,t))
                    continue
                b = rows.pop(p['key'])
                z = b['host']
                check(b['replay']==fingerprint(b['physical']) and b['physical']['commands_sha256']==p['commands']
                      and b['prefix']==p['states'] and b['ticket']['plan']==PLAN and z['skill']==t and
                      z['direct']==280-t and z['event']['end']==t and z['event']['remaining']==280-t and
                      z['event']['returned'] is z['stale_refused'] is True,'unverified return')
                actual.append((a,b,t))
                trials.append((a,b,t))
                ends.append(t)
            arms[mode] = dict(all=contrast(trials),early=contrast(actual),no_trigger=sum(t is None for a,b,t in trials),
                              at_horizon=sum(t==280 for a,b,t in trials),skill_ticks=sum(ends),
                              direct_ticks=sum(280-t for t in ends),first=min(ends,default=None),last=max(ends,default=None))
        per[src] = dict(arms=arms,ordering=dict(timing))
    check(not rows,'extra trials')
    return dict(schema='rua-early-return-card-v1',plan=PLAN,receipts=fingerprint(lead+rest),paired_starts=63,
                excluded_pairs=5,original_score=None,baseline_reused=126,no_op_reused=126,new_controls=126,
                validated_returns=126,ticks=280,hz=20,policy_calls=0,by_source=per)


if __name__=='__main__':
    print(canonical(rebuild()).decode())
