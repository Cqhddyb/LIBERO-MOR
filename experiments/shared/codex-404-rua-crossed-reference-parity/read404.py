"""Crossed composites: compare identical policies under two real command paths. Offline by default."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from fit404 import canonical,digest,need,read,save,sha,source,h,locked,select,PILOT,REST

FIT = 'db762f0aa8b57106a02d23bdac52c653d83a49462a70237c498536283020616b'
PHASES = {'pilot':PILOT, 'rest':REST}
ORDER = {'pilot':('direct','hybrid'), 'rest':('hybrid','direct')}


def plans(cat):
    design = locked(cat)
    fit = read(HERE/'fit.json')
    need(digest(fit)==FIT and fit['plan']==digest(design),'wrong fitted actor')
    p = design['sources']
    jobs = {}
    keys = set()
    for phase,ids in PHASES.items():
        pairs = [s['id'] for s in select(cat,ids)]
        jobs[phase] = {}
        for arm in ORDER[phase]:
            skill = p['direct.py'] if arm=='hybrid' else None
            plan = h.freeze(cat,pairs,p[arm+'.py'],skill,FIT,20)
            jobs[phase][arm] = plan
            for j in plan['registration']['jobs']:
                need(j['key'] not in keys, 'duplicate attempt')
                keys.add(j['key'])
    need(len(keys)==32, 'missing request')
    return jobs


def permit(schedule,phase):
    return dict(reader=source(HERE/'read404.py'),fit=FIT,phase=phase,
                plans=[dict(arm=k,pin=digest(schedule[phase][k])) for k in ORDER[phase]])


def compare(cat,plans,execution):
    fit = read(HERE/'fit.json')
    need(set(execution)==set(plans)=={'direct','hybrid'},'missing arm')
    graded = {arm:h.verify(cat,plan,digest(plan),execution[arm],digest(execution[arm])) for arm,plan in plans.items()}
    screen = {s['id']:s for s in cat['starts']}
    rows = []
    for k,(direct,hybrid) in enumerate(zip(execution['direct']['traces'],execution['hybrid']['traces'],strict=True)):
        d,b = [graded[arm]['report']['rows'][k] for arm in ('direct','hybrid')]
        need(all(d[f]==b[f] for f in ('pair','axis','side','assigned','swapped_read_only','completed')),
             'different task or verdict')
        need(all(direct[f]==hybrid[f] for f in ('screen','commands','raw','states')),'physical trajectory changed')
        for arm,trace in [('direct',direct),('hybrid',hybrid)]:
            n = 10 if arm=='hybrid' else 0
            need([r['writer'] for r in trace['blocks']]==['skill']*n+['direct']*(14-n),'wrong command ownership')
        need(all(x['packet']==y['packet'] and x['applied']==y['applied']
                 for x,y in zip(direct['blocks'],hybrid['blocks'],strict=True)), 'input or command mismatch')
        signals = [execution[a]['ledger']['records'][k]['signals'] for a in ('direct','hybrid')]
        need(signals[0]==signals[1], 'contact or other physical measurement changed')
        s = screen[d['pair']]
        mover,ref = s['meanings'][d['side']]
        heads = fit['heads'][['butter','chocolate_pudding'].index(mover)]
        actual = heads.index(direct['commands'])
        want = int(s['screen']['start']['gaps_um'][d['side']]<0)
        own = d['assigned']
        rows.append(dict(pair=d['pair'],side=d['side'],mover=mover,reference=ref,
                         wanted=('near','far')[want],applied=('near','far')[actual],right_head=actual==want,
                         first_target=own['first_target'],touched=own['first_target'] is not None,
                         protected=own['first_other'] is not None,strict=own['strict'],
                         low_impact=own['low_impact'],ever_lost=own['ever_lost'],lost_at_end=own['lost_at_end'],
                         opposite=d['swapped_read_only']['strict'],final_gap_um=own['final_gap_um'],
                         touched_during_skill=any(r[12]&4 for r in signals[1][:200]),
                         in_contact_on_return=sum(bool(signals[1][t-1][12]&4) for t in range(20,201,20))))
    return dict(rows=rows,transport={k:r['transport'] for k,r in graded.items()},
                result={k:digest(r) for k,r in graded.items()},pairs=graded['direct']['report']['pairs'])


def summarize(groups):
    rows = sorted([r for group in groups for r in group['rows']],key=lambda r:(r['pair'],r['side']))
    pairs = [p for group in groups for p in group['pairs']]
    need(len(rows)==len(pairs)*2 and len(set(p['pair'] for p in pairs))==len(pairs),'duplicate pair')
    counts = {key:sum(r[key] for r in rows) for key in ('right_head','touched','touched_during_skill','protected',
              'in_contact_on_return','strict','low_impact','ever_lost','lost_at_end','opposite')}
    perf = {}
    for arm in ('direct','hybrid'):
        total = Counter()
        for g in groups:
            total.update(g['transport'][arm])
        perf[arm] = dict(total)
    return dict(per_arm=len(rows),both=sum(p['signature']=='01' for p in pairs),starts=len(pairs),
                meanings=len({(r['mover'],r['reference']) for r in rows}),counts=counts,transport=perf,rows=rows)


def check(cat,schedule,phase):
    need(permit(schedule,phase)==read(HERE/(phase+'.release.json')),'unrecognized phase')
    meta = read(HERE/(phase+'.seal.json'))
    raw = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(raw==(canonical(doc)+'\n').encode('ascii') and digest(doc)==meta['evidence'],'invalid evidence')
    report = compare(cat,schedule[phase],doc)
    need(meta['report']==digest(report),'changed result')
    return report


def actor_check(folder):
    info = read(HERE/'fit.json')
    need(digest(info)==FIT and set(p.name for p in folder.iterdir())=={'direct.py','hybrid.py','motor.bin','visual.bin'},
         'unexpected actor files')
    for name in ('direct.py','hybrid.py'):
        need(source(folder/name)==source(HERE/name),'wrong adapter')
    for name,pin in info['actor_files'].items():
        need(sha((folder/name).read_bytes())==pin,'wrong fitted file')


def launch(cat,schedule,phase,folder,store):
    from vla_diag_pair_runtime import dispatch
    need(permit(schedule,phase)==read(HERE/(phase+'.release.json')) and
         not (HERE/(phase+'.seal.json')).exists(),'no active release')
    if phase=='rest':
        check(cat,schedule,'pilot')
    need(all(not (store/j['key']).exists() for p in schedule[phase].values() for j in p['registration']['jobs']),
         'already spent, no re-entry')
    for arm in ORDER[phase]:
        plan = schedule[phase][arm]
        actor_check(folder)
        need(not (store/'STOP').exists() and h.host_pin()==plan['host'],'stopped or changed source')
        dispatch(cat,plan,digest(plan),store,folder/(arm+'.py'),folder/'direct.py' if arm=='hybrid' else None)
        actor_check(folder)


def publish(cat,schedule,phase,store):
    need(permit(schedule,phase)==read(HERE/(phase+'.release.json')),'wrong release')
    doc = {}
    for arm,plan in schedule[phase].items():
        batch = store/('batch-'+digest(plan))
        e = read(batch/'evidence.json')
        result = h.verify(cat,plan,digest(plan),e,digest(e))
        need(read(batch/'result.json')==result and read(batch/'receipts.json')==e['ledger'],'changed private evidence')
        for job,row,trace in zip(plan['registration']['jobs'],e['ledger']['records'],e['traces'],strict=True):
            folder = store/job['key']
            raw = (folder/'applied.bin').read_bytes()
            need(read(folder/'issued.spent')==job['key'] and read(folder/'measured.json')['record']==row and
                 read(folder/'trace.json')==trace and read(folder/'replay.spent')['motion']==trace['replayed'] and
                 sha((folder/'input.bddl').read_bytes())==job['bddl'] and sha(raw)==trace['commands'] and
                 [sha(raw[k:k+560]) for k in range(0,len(raw),560)]==[b['applied'] for b in trace['blocks']],
                 'changed private tape, task or trace')
        doc[arm] = e
    report = compare(cat,schedule[phase],doc)
    with (HERE/(phase+'.json.gz')).open('xb') as f:
        f.write(gzip.compress((canonical(doc)+'\n').encode('ascii'),mtime=0))
    save(HERE/(phase+'.seal.json'),dict(evidence=digest(doc),report=digest(report)))
    return check(cat,schedule,phase)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--release',choices=PHASES)
    how.add_argument('--launch',choices=PHASES)
    how.add_argument('--publish',choices=PHASES)
    how.add_argument('--verify',choices=(*PHASES,'both'))
    how.add_argument('--preflight',action='store_true')
    cli.add_argument('--actor',type=Path)
    cli.add_argument('--store',type=Path)
    opt = cli.parse_args()
    book = h.catalog(opt.archive)
    jobs = plans(book)
    if opt.release:
        if opt.release=='rest':
            check(book,jobs,'pilot')
        release = permit(jobs,opt.release)
        save(HERE/(opt.release+'.release.json'),release)
        print(canonical(release))
    elif opt.launch:
        launch(book,jobs,opt.launch,opt.actor,opt.store)
    elif opt.preflight:
        if opt.actor:
            actor_check(opt.actor)
        if opt.store:
            need(all(not (opt.store/j['key']).exists() for group in jobs.values() for plan in group.values()
                     for j in plan['registration']['jobs']), 'key already consumed')
        print(digest(jobs),{k:permit(jobs,k) for k in PHASES})
    else:
        if opt.publish:
            parts = [publish(book,jobs,opt.publish,opt.store)]
        else:
            parts = [check(book,jobs,x) for x in (PHASES if opt.verify=='both' else (opt.verify,))]
        stats = summarize(parts)
        print(digest(stats),canonical(stats))
