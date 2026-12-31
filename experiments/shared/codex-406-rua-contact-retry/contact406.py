"""Four executed branches, one decision. No fitting or policy calls in --verify."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'codex-404-rua-crossed-reference-parity'
sys.path.insert(0, str(OLD))
import read404 as old
from read404 import h, read, save, sha, source, digest, canonical, need, PHASES

BASE = '590ec3116a7e72baa7eb54176d67a9a8aa8c79d726ff6131ecc7253526807f30'
CONDITIONS = ('clean', 'stall')
ARMS = {'clean_retry': ('retry.py', 'direct.py'), 'stall_keep': ('hybrid.py', 'stall.py'),
        'stall_retry': ('retry.py', 'stall.py')}
ORDER = {'pilot': list(ARMS), 'rest': list(reversed(ARMS))}
FILES = {p.name:p for p in (OLD/'direct.py', OLD/'hybrid.py', HERE/'retry.py', HERE/'stall.py')}
SIZE = 256*256*3


def commands(raw, stall, retry):
    need(len(raw)==280*28, 'wrong head length')
    tape = bytearray(raw)
    if stall:
        for i in range(120,160):
            tape[i*28:i*28+12] = bytes(12)
    if retry:
        tape[160*28:] = raw[120*28:240*28]
    return bytes(tape)


def block_hashes(tape):
    return [sha(tape[t:t+560]) for t in range(0,len(tape),560)]


def motors(folder):
    info = read(OLD/'fit.json')
    need(digest(info)==old.FIT, 'changed 404 training')
    for name, value in info['actor_files'].items():
        need(sha((folder/name).read_bytes())==value, 'changed 404 weights')
    raw = (folder/'motor.bin').read_bytes()
    table = {}
    for i, key in enumerate(sum(info['heads'], [])):
        head = raw[i*7840:(i+1)*7840]
        need(key==sha(head) and key not in table, 'wrong fitted head')
        table[key] = {}
        for fault in CONDITIONS:
            for response in ('keep','retry'):
                tape = commands(head, fault=='stall', response=='retry')
                table[key][fault+'_'+response] = dict(tape=sha(tape), blocks=block_hashes(tape))
    return table


def baseline(cat):
    prior = old.plans(cat)
    need(digest(old.summarize([old.check(cat,prior,p) for p in PHASES]))==BASE, 'unconfirmed baseline')
    return prior


def design(cat, actor=None):
    prior = baseline(cat)
    config = dict(ancestor=BASE, fit=old.FIT, sources={k:source(v) for k,v in FILES.items()},
                  heads=motors(actor) if actor else read(HERE/'design.json')['config']['heads'])
    jobs = {}
    used = {j['key'] for phase in prior.values() for p in phase.values() for j in p['registration']['jobs']}
    need(len(used)==32, 'prior overlap')
    for phase, order in ORDER.items():
        jobs[phase] = {}
        for arm in order:
            upper, skill = ARMS[arm]
            p = h.freeze(cat, prior[phase]['hybrid']['ids'], source(FILES[upper]), source(FILES[skill]), old.FIT, 20)
            for j in p['registration']['jobs']:
                need(j['key'] not in used, 'reused request')
                used.add(j['key'])
            jobs[phase][arm] = p
    need(len(used)==80, 'missing branch')
    return dict(config=config, plans=jobs)


def permit(plan, phase):
    return dict(phase=phase, design=digest(plan), reader=source(Path(__file__)), order=ORDER[phase],
                pins={k:digest(v) for k,v in plan['plans'][phase].items()})


def observation(actor, trace, job):
    ids = [trace['blocks'][t]['packet'] for t in (6,8)]
    raw = (actor/'observations'/ids[1]).read_bytes()
    text = h.pairs.reference.generate(int(job['pair'].split('-')[1]),job['side'])[0]['instruction'].encode()
    prefix = len(text).to_bytes(4,'little')+text
    n = len(prefix)+SIZE*2+36
    packets = (raw[:n],raw[n:])
    need(len(raw)==n*2 and [sha(x) for x in packets]==ids and all(x.startswith(prefix) for x in packets),
         'wrong archived decision observations')
    x,y = [struct.unpack_from('<f',p,n-36)[0] for p in packets]
    frames = [p[len(prefix):n-36] for p in packets]
    views = [frames[0][:SIZE], frames[1][:SIZE], frames[1][SIZE:]]
    return dict(packets=ids, dx_um=round((y-x)*1e6), images=list(map(sha,views))), views


def match(left, right, ticks):
    """The input after the last shared tick is part of the match, not its next command."""
    n = ticks//20
    a,b = [t['blocks'] for _,t in (left,right)]
    need([r['packet'] for r in a[:n+1]]==[r['packet'] for r in b[:n+1]] and
         [r['applied'] for r in a[:n]]==[r['applied'] for r in b[:n]] and left[0][:ticks]==right[0][:ticks],
         'prefix or decision input mismatch')


def verify_arm(trace, expected, retry):
    count = 8 if retry else 10
    need([b['writer'] for b in trace['blocks']]==['skill']*count+['direct']*(14-count), 'wrong owner')
    need([b['applied'] for b in trace['blocks']]==expected['blocks'] and trace['commands']==expected['tape'],
         'wrong condition, displacement, retry or tail')


def inspect(cat, plan, phase, doc):
    need(set(doc)=={'branches','decisions'} and set(doc['branches'])==set(ARMS), 'incomplete factorial')
    primary = json.loads(gzip.decompress((OLD/(phase+'.json.gz')).read_bytes()))
    need(digest(primary)==read(OLD/(phase+'.seal.json'))['evidence'], 'changed reference')
    evidence = dict(clean_keep=primary['hybrid'], **doc['branches'])
    plans = dict(clean_keep=old.plans(cat)[phase]['hybrid'], **plan['plans'][phase])
    grades = {k:h.verify(cat,p,digest(p),evidence[k],digest(evidence[k])) for k,p in plans.items()}
    rows = []
    seen = set()
    for i, job in enumerate(plans['clean_keep']['registration']['jobs']):
        head = evidence['clean_keep']['traces'][i]['commands']
        cells = {}
        for a,e in evidence.items():
            r = e['ledger']['records'][i]
            need(all(job[k]==r['binding'][k] for k in job if k!='key'), 'different assigned request')
            cells[a] = r['signals'], e['traces'][i]
            verify_arm(cells[a][1],plan['config']['heads'][head][a],a.endswith('_retry'))
        match(cells['clean_keep'],cells['stall_keep'],120)
        for cond in CONDITIONS:
            keep,retry = cond+'_keep',cond+'_retry'
            match(cells[keep],cells[retry],160)
            signals,trace = cells[retry]
            key = trace['blocks'][8]['packet']
            obs = doc['decisions'][key]
            need(key not in seen and set(obs)=={'packets','images','dx_um'} and
                 obs['packets']==[trace['blocks'][k]['packet'] for k in (6,8)] and
                 type(obs['dx_um']) is int and abs(obs['dx_um'])<1000000 and len(obs['images'])==3 and
                 all(h.valid(v) for v in obs['images']), 'unmatched decision record')
            seen.add(key)
            def result(arm):
                row = grades[arm]['report']['rows'][i]
                a = row['assigned']
                return dict(strict=a['strict'], opposite=row['swapped_read_only']['strict'], low_impact=a['low_impact'],
                            ever_lost=a['ever_lost'], lost_at_end=a['lost_at_end'], gap_um=a['final_gap_um'],
                            protected=a['first_other'] is not None)
            rows.append(dict(pair=job['pair'],side=job['side'],condition=cond,observation=obs,
                             in_contact=bool(signals[159][12]&4),keep=result(keep),retry=result(retry)))
        a,b = rows[-2:]
        need(a['observation']['images'][0]==b['observation']['images'][0], 'different reference frames')
    need(set(doc['decisions'])==seen, 'extra observations')
    return dict(rows=rows,transport={k:g['transport'] for k,g in grades.items()})


def choose(rows, choices):
    need(len(rows)==len(choices) and all(type(b) is bool for b in choices), 'one binary decision per row')
    def by_condition(cond):
        pairs = Counter()
        rescue = harm = saved = cost = 0
        results = []
        actions = 0
        for r,b in zip(rows,choices,strict=True):
            if r['condition']!=cond:
                continue
            k,t = r['keep']['strict'],r['retry']['strict']
            rescue += t and not k
            harm += k and not t
            saved += b and t and not k
            cost += b and k and not t
            a = r['retry' if b else 'keep']
            results.append(a)
            pairs[r['pair']] += a['strict']
            actions += b
        opportunities = lambda n,d: None if not d else [n,d]
        return dict(n=len(results),starts=len(pairs),both=sum(n==2 for n in pairs.values()),takeover=actions,
                    rescue=opportunities(saved,rescue),damage=opportunities(cost,harm),
                    **{k:sum(a[k] for a in results) for k in ('strict','low_impact','opposite','ever_lost','lost_at_end','protected')})
    return {c:by_condition(c) for c in CONDITIONS}


def summarize(parts):
    rows = sorted([r for p in parts for r in p['rows']], key=lambda r:(r['pair'],r['side'],r['condition']))
    groups = {r['pair'] for r in rows}
    keys = {(r['pair'],r['side'],r['condition']) for r in rows}
    need(groups and len(rows)==len(keys)==len(groups)*4 and keys=={(g,s,c) for g in groups
            for s in range(2) for c in CONDITIONS}, 'missing or repeated request')
    values = {'keep':[False]*len(rows),'retry':[True]*len(rows),
              'proprio':[abs(r['observation']['dx_um'])<10000 for r in rows],
              'ceiling':[r['retry']['strict'] and not r['keep']['strict'] for r in rows]}
    totals = {a:dict(sum((Counter(p['transport'][a]) for p in parts),Counter())) for a in parts[0]['transport']}
    return dict(requests=2*len(groups),new_episodes=len(groups)*6,old_episodes=len(groups)*2,
                contact={c:sum(r['in_contact'] for r in rows if r['condition']==c) for c in CONDITIONS},
                strategies={k:choose(rows,v) for k,v in values.items()},transport=totals,rows=rows)


def check(cat,plan,phase):
    need(permit(plan,phase)==read(HERE/(phase+'.release.json')), 'unrecognized permit')
    raw = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    seal = read(HERE/(phase+'.seal.json'))
    need(raw==(canonical(doc)+'\n').encode('ascii') and digest(doc)==seal['evidence'], 'changed evidence')
    report = inspect(cat,plan,phase,doc)
    need(digest(report)==seal['report'], 'report drift')
    return report


def actor_check(folder, plan):
    need(set(f.name for f in folder.iterdir())=={*FILES,'motor.bin','visual.bin','observations'} and
         all(source(folder/name)==v for name,v in plan['config']['sources'].items()) and
         motors(folder)==plan['config']['heads'], 'wrong actor folder')


def launch(cat,plan,phase,actor,store):
    from vla_diag_pair_runtime import dispatch
    need(permit(plan,phase)==read(HERE/(phase+'.release.json')) and
         not (HERE/(phase+'.seal.json')).exists(), 'no active permit')
    if phase=='rest':
        check(cat,plan,'pilot')
    group = plan['plans'][phase]
    need(all(not (store/j['key']).exists() for p in group.values() for j in p['registration']['jobs']),
         'spent key, no re-entry')
    for a in ORDER[phase]:
        actor_check(actor,plan)
        p = group[a]
        need(not (store/'STOP').exists() and h.host_pin()==p['host'], 'manual stop or source drift')
        upper, skill = ARMS[a]
        dispatch(cat,p,digest(p),store,actor/upper,actor/skill)
        actor_check(actor,plan)


def publish(cat,plan,phase,actor,store):
    actor_check(actor,plan)
    need(permit(plan,phase)==read(HERE/(phase+'.release.json')), 'wrong permit')
    doc = dict(branches={}, decisions={})
    for arm,p in plan['plans'][phase].items():
        batch = store/('batch-'+digest(p))
        e = read(batch/'evidence.json')
        result = h.verify(cat,p,digest(p),e,digest(e))
        need(result==read(batch/'result.json') and e['ledger']==read(batch/'receipts.json') and
             read(batch/'plan.json')==p, 'batch mismatch')
        for j,r,t in zip(p['registration']['jobs'],e['ledger']['records'],e['traces'],strict=True):
            folder = store/j['key']
            raw = (folder/'applied.bin').read_bytes()
            measured = read(folder/'measured.json')
            need(read(folder/'issued.spent')==j['key'] and read(folder/'trace.json')==t and
                 read(folder/'replay.spent')==dict(commands=t['commands'],motion=t['replayed']) and
                 measured==dict(record=r,trace={k:v for k,v in t.items() if k not in ('replayed','replay_ns')}) and
                 sha((folder/'input.bddl').read_bytes())==j['bddl'] and sha(raw)==t['commands'] and
                 block_hashes(raw)==[b['applied'] for b in t['blocks']], 'missing local provenance')
            if arm.endswith('_retry'):
                obs,_ = observation(actor,t,j)
                doc['decisions'][obs['packets'][1]] = obs
        doc['branches'][arm] = e
    report = inspect(cat,plan,phase,doc)
    with (HERE/(phase+'.json.gz')).open('xb') as out:
        out.write(gzip.compress((canonical(doc)+'\n').encode('ascii'),mtime=0))
    save(HERE/(phase+'.seal.json'),dict(evidence=digest(doc),report=digest(report)))
    return check(cat,plan,phase)


def locked(cat):
    plan = design(cat)
    need(canonical(plan)==canonical(read(HERE/'design.json')),'design drift')
    return plan


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--actor',type=Path)
    cli.add_argument('--store',type=Path)
    how = cli.add_mutually_exclusive_group(required=True)
    for key in ('freeze','preflight'):
        how.add_argument('--'+key,action='store_true')
    for key in ('release','launch','publish'):
        how.add_argument('--'+key,choices=PHASES)
    how.add_argument('--verify',choices=(*PHASES,'both'))
    opt = cli.parse_args()
    cat = h.catalog(opt.archive)
    if opt.freeze:
        old.actor_check(opt.actor)
        save(HERE/'design.json',design(cat,opt.actor))
    plan = locked(cat)
    if opt.release:
        if opt.release=='rest':
            check(cat,plan,'pilot')
        release = permit(plan,opt.release)
        save(HERE/(opt.release+'.release.json'),release)
        print(canonical(release))
    elif opt.launch:
        launch(cat,plan,opt.launch,opt.actor,opt.store)
    elif opt.freeze or opt.preflight:
        if opt.preflight and opt.actor:
            actor_check(opt.actor,plan)
        if opt.store:
            need(all(not (opt.store/j['key']).exists() for group in plan['plans'].values()
                     for p in group.values() for j in p['registration']['jobs']), 'existing key')
        print(digest(plan),source(Path(__file__)))
    else:
        if opt.publish:
            parts = [publish(cat,plan,opt.publish,opt.actor,opt.store)]
        else:
            parts = [check(cat,plan,p) for p in (PHASES if opt.verify=='both' else [opt.verify])]
        stats = summarize(parts)
        print(digest(stats),canonical({k:v for k,v in stats.items() if k!='rows'}))


if __name__=='__main__':
    main()
