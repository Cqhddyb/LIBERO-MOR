"""One matched direct/hybrid calibration of the public gain extension."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-404-rua-crossed-reference-parity'
sys.path[:0] = [str(OLD),str(HERE.parents[2]/'scripts')]
import read404 as old
import vla_diag_rua_gain as g
from vla_diag_rua_gain import h, canonical, digest, need, read, save, sha, source

PHASES = old.PHASES


def design(cat):
    schedule = old.plans(cat)
    bases, plans, keys = {}, {}, set()
    for phase in PHASES:
        old.check(cat,schedule,phase)
        doc = json.loads(gzip.decompress((OLD/(phase+'.json.gz')).read_bytes()))
        plans[phase], bases[phase] = {}, {}
        for arm in old.ORDER[phase]:
            a, e = schedule[phase][arm], doc[arm]
            base = bases[phase][arm] = (a,digest(a),e,digest(e))
            b = plans[phase][arm] = g.freeze(cat,base)
            for p in (a,b):
                for j in p['registration']['jobs']:
                    need(j['key'] not in keys,'repeated control key')
                    keys.add(j['key'])
    need(len(keys)==64, 'wrong identity count')
    return bases,plans


def permit(plans,phase):
    return dict(reader=source(Path(__file__)), baseline=old.FIT, phase=phase,
                order=list(old.ORDER[phase]), plans={k:digest(p) for k,p in plans[phase].items()})


def eligibility(cat, design, phase, folder, store):
    bases,plans = design
    old.actor_check(folder)
    need(store.is_dir() and not (store/'STOP').exists(),'stopped')
    for arm,p in plans[phase].items():
        need(not (store/('batch-'+digest(p))).exists() and
             all(not (store/j['key']).exists() for j in p['registration']['jobs']),'spent control or batch')
        for row in bases[phase][arm][2]['ledger']['records']:
            key = row['binding']['key']
            need(read(store/key/'issued.spent')==key and read(store/key/'measured.json')['record']==row,
                 'wrong baseline store')
    if phase=='rest' and (HERE/'pilot.seal.json').exists():
        check(cat,design,'pilot')


def issue(cat, design, phase, folder, store):
    import vla_diag_rua_gain_runtime as rt
    bases,plans = design
    eligibility(cat,design,phase,folder,store)
    need(read(HERE/(phase+'.release.json'))==permit(plans,phase) and
         not (HERE/(phase+'.seal.json')).exists() and
         (phase=='pilot' or (HERE/'pilot.seal.json').exists()),'unreleased or closed')
    for arm in old.ORDER[phase]:
        old.actor_check(folder)
        p = plans[phase][arm]
        rt.dispatch(cat,bases[phase][arm],p,digest(p),store,folder/(arm+'.py'),
                    folder/'direct.py' if arm=='hybrid' else None)
        old.actor_check(folder)


def paired(cat, design, phase, doc):
    bases,plans = design
    need(set(doc)=={'direct','hybrid'}, 'missing arm')
    results = {}
    for arm,ev in doc.items():
        p = plans[phase][arm]
        results[arm] = g.verify(cat,bases[phase][arm],p,digest(p),ev,digest(ev))
        n = 10 if arm=='hybrid' else 0
        for tr in ev['traces']:
            need([b['writer'] for b in tr['blocks']]==['skill']*n+['direct']*(14-n),'unexpected writer')
    a,b = doc['direct'],doc['hybrid']
    checks = []
    for i,(x,y) in enumerate(zip(a['traces'],b['traces'],strict=True)):
        checks.append(dict(proposals=a['proposals'][i]['blocks']==b['proposals'][i]['blocks'],
            inputs=all(u['packet']==v['packet'] for u,v in zip(x['blocks'],y['blocks'],strict=True)),
            delivered=all(u['applied']==v['applied'] for u,v in zip(x['blocks'],y['blocks'],strict=True)),
            physical=all(x[k]==y[k] for k in ('states','raw','commands','screen')),
            signals=a['ledger']['records'][i]['signals']==b['ledger']['records'][i]['signals'],
            verdicts=results['direct']['rows'][i]['gain']==results['hybrid']['rows'][i]['gain']))
    return dict(results=results,checks=checks)


def summarize(parts):
    checks = [row for part in parts for row in part['checks']]
    equality = {k:sum(test[k] for test in checks) for k in checks[0]}
    arms = {}
    for arm in ('direct','hybrid'):
        results = [p['results'][arm] for p in parts]
        rows = [r for result in results for r in result['rows']]
        times = {}
        for mode in ('clean','gain'):
            c = Counter()
            for result in results:
                c.update(result['transport'][mode])
            times[mode] = dict(c)
        arms[arm] = dict(card=g.card(rows), transport=times, rows=rows)
    return dict(protocol=g.VERSION,clock='lockstep',certified=False,paired=equality,
                all_equal=sum(all(t.values()) for t in checks),arms=arms)


def check(cat, design, phase):
    need(permit(design[1],phase)==read(HERE/(phase+'.release.json')),'release changed')
    raw = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(raw==(canonical(doc)+'\n').encode('ascii'),'noncanonical evidence')
    report = paired(cat,design,phase,doc)
    need(read(HERE/(phase+'.seal.json'))==dict(evidence=digest(doc),report=digest(report)),'closure changed')
    return report


def publish(cat, design, phase, store):
    bases,plans = design
    need(permit(plans,phase)==read(HERE/(phase+'.release.json')), 'wrong release')
    doc = {}
    for arm,p in plans[phase].items():
        folder = store/('batch-'+digest(p))
        ev = doc[arm] = read(folder/'evidence.json')
        result = g.verify(cat,bases[phase][arm],p,digest(p),ev,digest(ev))
        need(read(folder/'plan.json')==p and read(folder/'result.json')==result,'different local closure')
        for j,r,t,w in zip(p['registration']['jobs'],ev['ledger']['records'],ev['traces'],ev['proposals'],strict=True):
            root = store/j['key']
            tr = {k:v for k,v in t.items() if k not in ('replayed','replay_ns')}
            need(read(root/'issued.spent')==j['key'] and sha((root/'input.bddl').read_bytes())==j['bddl'] and
                 read(root/'measured.json')==dict(record=r,trace=tr,proposal=w) and read(root/'trace.json')==t and
                 read(root/'replay.spent')==dict(commands=t['commands'],motion=t['replayed']), 'wrong local receipt')
            before,after = ((root/(k+'.bin')).read_bytes() for k in ('proposal','applied'))
            need(g.proof(j['key'],before,after,t['blocks'],p['actor']['chunk'])==w and sha(after)==t['commands'],
                 'altered command evidence')
    report = paired(cat,design,phase,doc)
    raw = (canonical(doc)+'\n').encode('ascii')
    need(not any(v in raw for v in (b'@',b'D:/',b'/data/',b'GPU-',b'.bin')), 'private data in projection')
    with (HERE/(phase+'.json.gz')).open('xb') as f:
        f.write(gzip.compress(raw,mtime=0))
    save(HERE/(phase+'.seal.json'),dict(evidence=digest(doc),report=digest(report)))
    return check(cat,design,phase)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    how = cli.add_mutually_exclusive_group(required=True)
    for op in ('preflight','release','issue','publish'):
        how.add_argument('--'+op,choices=PHASES)
    how.add_argument('--verify',choices=(*PHASES,'both'))
    cli.add_argument('--actor',type=Path)
    cli.add_argument('--store',type=Path)
    opt = cli.parse_args()
    book = h.catalog(opt.archive)
    bundle = design(book)
    if opt.preflight or opt.release:
        phase = opt.preflight or opt.release
        eligibility(book,bundle,phase,opt.actor,opt.store)
        spec = permit(bundle[1],phase)
        if opt.release:
            need(phase=='pilot' or (HERE/'pilot.seal.json').exists(),'pilot not closed')
            save(HERE/(phase+'.release.json'),spec)
        print(digest(bundle[1]),canonical(spec))
    elif opt.issue:
        issue(book,bundle,opt.issue,opt.actor,opt.store)
    else:
        if opt.publish:
            parts = [publish(book,bundle,opt.publish,opt.store)]
        else:
            parts = [check(book,bundle,k) for k in (PHASES if opt.verify=='both' else [opt.verify])]
        report = summarize(parts)
        print(digest(report), canonical(dict(equal=report['paired'],cards={k:v['card'] for k,v in report['arms'].items()})))
