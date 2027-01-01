"""Detect long worker waits hidden by aggregate lockstep clocks. Read-only, not a Pace score."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua as rua
from vla_diag_pair_host import SHARED, canonical, digest, need, read, save

TICK = 50_000_000
PHASES = ('pilot','rest')
SHORT = SHARED/'codex-404-rua-crossed-reference-parity'
LIVE = SHARED/'codex-413-rua-live-takeover'
DIRECT_SEALS = ['33892dea6e36e88180ebd082927b8c60ae90e4c8fcd263f24bdc5269d9cc7b14',
                '5db22ad66a6a773d78e5fff34bc11be089bc4bc8c2831dbdc2e35d65feffc4b7']
LIVE_SEALS = ['9692e8f3372ab9e9ace246e054343b27d2d85914422bc7ec4d492ce7f81f8950',
              'def9887a910fe1198634a527fbedcba255551b2b916bfe012d220d7e12ce2924']


def bounds(waits,wall,span):
    """Exact only for arbitrary nonnegative integer-ns allocation of the unlocalized overhead."""
    need(waits and all(type(v) is int and v>=0 for v in (*waits,wall,span)) and span>0 and wall>=sum(waits),
         'invalid serial clock')
    remaining = wall-sum(waits)
    over = sum(w>span for w in waits)
    low = max(over,int(wall>len(waits)*span))
    high = over
    for cost in sorted(span+1-w for w in waits if w<=span):
        if cost>remaining:
            break
        remaining -= cost
        high += 1
    return [low,high]


def inspect(job,record,trace,h,passed,model=None):
    """Called after the native host has verified identity, grants, clocks, replay and task success."""
    span = h*TICK
    blocks = trace['blocks']
    wall,sim = record['wall_ns'],record['sim_us']*1000
    waits = [b['upper_ns']+b['skill_ns'] for b in blocks]
    need(type(passed) is bool and type(h) is int and h>0 and blocks and len(blocks)*span==sim and
         record['wait_ns']==sum(waits) and wall>sum(waits)+trace['camera']['ns'], 'missing or counted twice')
    switch = [i for i in range(1,len(blocks)) if blocks[i-1]['writer']=='skill' and blocks[i]['writer']=='direct']
    late = [i for i,w in enumerate(waits) if w>span]
    peak = waits.index(max(waits))
    details = None
    if model is not None:
        need(len(blocks)==14 and h==20 and type(model) is int and 0<model<blocks[8]['upper_ns'],
             'live exchange must be inside the ninth upper wait')
        details = dict(block=9,inside_upper_ns=model,alone_over=model>span,wait_over=8 in late,
                       switch=8 in switch,peak=peak==8)
    return dict(request=job['request'],strict=passed,wall_ns=wall,sim_ns=sim,wait_ns=sum(waits),
                camera_ns=trace['camera']['ns'],other_ns=wall-sum(waits)-trace['camera']['ns'],
                upper_ns=sum(b['upper_ns'] for b in blocks),skill_ns=sum(b['skill_ns'] for b in blocks),
                block_span_ns=span,blocks=len(blocks),over_count=len(late),over_blocks=[i+1 for i in late],
                first_over=late[0]+1 if late else None,peak_block=peak+1,peak_wait_ns=waits[peak],
                excess_ns=sum(waits[i]-span for i in late),switches=len(switch),
                over_at_switch=len(set(late)&set(switch)),over_when_delegated=sum(blocks[i]['writer']=='skill' for i in late),
                over_at_other_direct=sum(i not in switch and blocks[i]['writer']=='direct' for i in late),
                arbitrary_allocation_bounds=bounds(waits,wall,span),model=details)


def batch(cat,plan,pin,ev,seal,model_calls=None):
    panel = rua.route(plan,pin)
    result = rua.HOSTS[panel].verify(cat,plan,pin,ev,seal)
    card = rua.summary(panel,result,ev)
    if panel=='pairs':
        jobs,records = plan['registration']['jobs'],ev['ledger']['records']
        strict = [r['assigned']['strict'] for r in result['report']['rows']]
    else:
        jobs,records = plan['jobs'],ev['records']
        strict = [r['grade']['strict'] for r in result['rows']]
    calls = model_calls if model_calls is not None else [None]*len(jobs)
    rows = [inspect(j,r,t,plan['actor']['chunk'],success,m) for j,r,t,success,m in
            zip(jobs,records,ev['traces'],strict,calls,strict=True)]
    checks = ('wall_ns','sim_ns','wait_ns','upper_ns','skill_ns','camera_ns','other_ns')
    need(sum(r['blocks'] for r in rows)==result['transport']['blocks'] and
         all(sum(r[k] for r in rows)==card['transport'][k] for k in checks) and
         sum(r['switches'] for r in rows)==card['transport']['switch_to_direct'] and
         sum(r['strict'] for r in rows)==card['outcomes']['strict'],'disagrees with native report')
    return dict(panel=panel,pin=pin,seal=seal,actor=digest(plan['actor']),native=digest(result),rows=rows)


def combine(parts):
    need(parts and len({(p['actor'],p['panel']) for p in parts})==1,'mixed actor or protocol')
    rows = [r for p in parts for r in p['rows']]
    need(rows and len({r['request'] for r in rows})==len(rows) and len({r['block_span_ns'] for r in rows})==1,
         'duplicate request or inconsistent chunk')
    total = {k:sum(r[k] for r in rows) for k in ('blocks','strict','switches','over_count','over_at_switch',
             'over_when_delegated','over_at_other_direct','wall_ns','sim_ns','wait_ns','upper_ns','skill_ns',
             'camera_ns','other_ns','excess_ns')}
    need(total['over_count']==total['over_at_switch']+total['over_when_delegated']+total['over_at_other_direct'],
         'incorrect wait attribution')
    within = [r for r in rows if r['wall_ns']<=r['sim_ns']]
    hidden = [r for r in within if r['over_count']]
    calls = [r['model'] for r in rows if r['model'] is not None]
    need(len(calls) in (0,len(rows)),'incomplete model binding')
    total.update(episodes=len(rows),within_sim=len(within),any_over=sum(bool(r['over_count']) for r in rows),
                 within_and_over=len(hidden),strict_within_and_over=sum(r['strict'] for r in hidden),
                 peak_wait_ns=max(r['peak_wait_ns'] for r in rows),
                 first_over_hist=dict(Counter(str(r['first_over']) for r in rows if r['over_count'])),
                 arbitrary_allocation_bounds=[sum(r['arbitrary_allocation_bounds'][k] for r in rows) for k in (0,1)],
                 model=None if not calls else {k:sum(m[k] for m in calls) for k in
                         ('inside_upper_ns','alone_over','wait_over','switch','peak')})
    return dict(panel=parts[0]['panel'],actor=parts[0]['actor'],block_span_ns=rows[0]['block_span_ns'],
                pins=[{k:p[k] for k in ('pin','seal','native')} for p in parts],totals=total,rows=rows)


def original(folder,phase,seal):
    raw = gzip.decompress((folder/(phase+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(raw==(canonical(doc)+'\n').encode('ascii') and digest(doc)==seal,'wrong original evidence')
    return doc


def examples(archive=None):
    sys.path[:0] = [str(SHORT),str(LIVE)]
    import read404, live413
    with rua.archive402(archive) as path:
        data = live413.locked(path)
    cat,spec,_,_ = data
    direct = read404.plans(cat)
    need(digest(direct)=='041bde658680108fcfe1868437649e733b97148dad3e0e599264d9beed5b831f','404 schedule')
    parts = {name:[] for name in ('direct','hybrid','clean','stall')}
    refs,online = [],[]
    for phase,a,b in zip(PHASES,DIRECT_SEALS,LIVE_SEALS,strict=True):
        refs.append(read404.check(cat,direct,phase))
        online.extend(live413.check(data,phase)['rows'])
        ctrl,live = original(SHORT,phase,a),original(LIVE,phase,b)
        for name in parts:
            if name in ctrl:
                plan,ev,calls = direct[phase][name],ctrl[name],None
            else:
                plan = spec['batches'][phase][name]['plan']
                ev = live[name]['evidence']
                calls = [turn['wait_ns'] for turn in live[name]['turns']]
            parts[name].append(batch(cat,plan,digest(plan),ev,digest(ev),calls))
    base = read404.summarize(refs)
    live = live413.summarize(online)
    need(digest(base)=='590ec3116a7e72baa7eb54176d67a9a8aa8c79d726ff6131ecc7253526807f30' and
         digest(live)==rua.LIVE_REPORT,'source summary drift')
    panels = {name:combine(v) for name,v in parts.items()}
    req = {r['request'] for r in panels['direct']['rows']}
    need(len(req)==16 and all({r['request'] for r in panel['rows']}==req for panel in panels.values()),
         'unpaired or incomplete conditions')
    need(sum(panels[k]['totals']['model']['inside_upper_ns'] for k in ('clean','stall'))==
         live['transport']['model_wait_ns'],'double counted model time')
    return dict(sources={'404':digest(base),'413':digest(live)},panels=panels)


def external(plan,pin,file,seal,archive=None):
    p = read(plan)
    cat = rua.catalog(rua.route(p,pin),archive)
    ev = rua.contacts.ref.read(file) if file.suffix=='.gz' else read(file)
    return dict(sources={},panels={'submitted':combine([batch(cat,p,pin,ev,seal)])})


def report(result):
    return dict(schema='rua-block-wait-v1',clock='lockstep',pace_score=None,certified=False,
                reference='chunk x 50 ms; worker round trip only, not elapsed block duration',
                bounds='arbitrary allocation of non-worker time within each episode, not observed deadlines',**result)


def text(card):
    lines = ['Lockstep. Long waits are measured; missed deployment deadlines and Pace SR are not.',
             'panel | strict | wall <= sim | any long wait | both (strict) | long waits / blocks | at switch / switches']
    for k,v in card['panels'].items():
        t = v['totals']
        lines.append(f"{k} | {t['strict']}/{t['episodes']} | {t['within_sim']} | {t['any_over']} | "
                     f"{t['within_and_over']} ({t['strict_within_and_over']}) | {t['over_count']}/{t['blocks']} | "
                     f"{t['over_at_switch']}/{t['switches'] if t['switches'] else 'NA'}")
    return '\n'.join(lines+['Card SHA-256: '+digest(card)])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    kind = cli.add_mutually_exclusive_group(required=True)
    kind.add_argument('--example',action='store_true')
    kind.add_argument('--batch',nargs=4,metavar=('PLAN','PIN','EVIDENCE','SEAL'))
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--text',action='store_true')
    args = cli.parse_args()
    if args.example:
        result = examples(args.pairs_zip)
    else:
        plan,pin,ev,seal = args.batch
        result = external(Path(plan),pin,Path(ev),seal,args.pairs_zip)
    card = report(result)
    if args.out:
        save(args.out,card)
    print(text(card) if args.text else canonical(card))


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,OSError,IndexError) as e:
        raise SystemExit(f'Block audit failed: {e}') from e
