"""Offline registration and independent verification for matched online feedback control."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import shutil
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-406-rua-contact-retry')]
import contact406 as base
from contact406 import h, need, digest, canonical, read, save, sha, source
from vla_diag_rua_tick_audit import audit, VERSION, N, LIMIT
import vla_diag_rua_criteria as checks

ARMS = {'direct_clean':('feedback.py',None), 'hybrid_clean':('handover.py','direct.py'),
        'hybrid_stall':('handover.py','stall.py'), 'direct_stall':('blocked.py',None)}
PHASES = {'pilot':'400-52', 'rest':'400-56'}
FILES = {'direct.py':base.OLD/'direct.py', 'stall.py':base.HERE/'stall.py',
         **{k:HERE/k for k in ('feedback.py','blocked.py','handover.py')}}
PREVIOUS = 'e7157472748f714017a8396938a5ba0281af7ab494c91855365f2927d5e09160'


def design(cat):
    plan = base.locked(cat)
    need(digest(plan) == PREVIOUS, 'unconfirmed control heads')
    actor = {k:source(f) for k,f in FILES.items()}
    code = [HERE/'paired431.py', HERE/'live431.py', Path(base.__file__)]
    code += [h.SCRIPTS/('vla_diag_rua_'+k+'.py') for k in ('physical_clock','tick_audit','stream_clock',
                                                          'preflight','criteria')]
    src = {p.name:source(p) for p in code}
    previous = {j['key'] for group in plan['plans'].values() for p in group.values() for j in p['registration']['jobs']}
    jobs = {}
    keys = set()
    for phase, pair in PHASES.items():
        jobs[phase] = []
        for arm in (ARMS if phase=='pilot' else reversed(ARMS)):
            up, skill = ARMS[arm]
            # Neither the batch, ordinal, receipt location nor later audit code can change the identity.
            identity = dict(clock=VERSION, chunk=20, upper=actor[up], skill=actor[skill] if skill else None,
                            feedback=actor['feedback.py'], fit=base.old.FIT)
            for job in h.pairs.registration(cat, digest(identity), [pair])['jobs']:
                keys.add(job['key'])
                jobs[phase].append(dict(arm=arm, job=job))
    need(len(keys)==16 and not previous.intersection(keys), 'reused physical key')
    return dict(clock=VERSION, archive=h.ARCHIVE, host=h.host_pin(), src=src, actor=actor,
                fit=base.old.FIT, source_controls=PREVIOUS, timer_ms=1, batches=jobs)


def locked(cat):
    p = design(cat)
    need(canonical(p) == canonical(read(HERE/'plan.json')), 'plan or source changed')
    return p


def ticket(plan, phase):
    prior = digest(read(HERE/'pilot.seal.json')) if phase=='rest' else None
    return dict(plan=digest(plan), phase=phase, jobs=digest(plan['batches'][phase]), prior=prior)


def authorize(plan, phase):
    t = ticket(plan,phase)
    need(read(HERE/(phase+'.release.json'))==t, 'not authorized')
    return t


def actor_check(folder, plan):
    cfg = read(base.HERE/'design.json')
    need(not folder.is_relative_to(h.ROOT) and {p.name for p in folder.iterdir()}=={*FILES,'visual.bin','motor.bin'}
         and all(source(folder/name)==pin for name,pin in plan['actor'].items()) and digest(cfg)==PREVIOUS and
         base.motors(folder)==cfg['config']['heads'], 'wrong adapter, fit or proposal library')


def prepare(cat, store, folder, original):
    need(not folder.is_relative_to(h.ROOT) and not folder.exists() and store.is_dir() and
         not store.is_relative_to(h.ROOT) and not (store/'STOP').exists(), 'wrong private location or stop')
    base.old.actor_check(original)
    p = design(cat)
    need(all(not (store/r['job']['key']).exists() for group in p['batches'].values() for r in group),'spent')
    folder.mkdir(exist_ok=False)
    for f in [*FILES.values(), original/'motor.bin',original/'visual.bin']:
        shutil.copyfile(f,folder/f.name)
    actor_check(folder,p)
    save(HERE/'plan.json',p)


def feedback(rows, packets, text):
    """Re-read exact public IPC bytes, not privileged physics, for both points of the decision."""
    raw = text.encode('utf8')
    prefix = len(raw).to_bytes(4,'little')+raw
    size = 256*256*3
    for packet,r in zip(packets,rows,strict=True):
        images = packet[len(prefix):-36]
        need(packet.startswith(prefix) and len(images)==2*size and sha(packet)==r['packet'] and
             sha(packet[-36:])==r['state'] and sha(images[:size])==r['front'] and sha(images[size:])==r['wrist'],
             'mixed view, state or instruction')
    if len(rows)<9 or rows[8]['writer']=='unasked':
        return None
    x,y = [struct.unpack('<f',packets[i][-36:-32])[0] for i in (6,8)]
    return round((y-x)*1_000_000)


def validate_path(arm, rows, head, dx):
    cfg = read(base.HERE/'design.json')
    need(digest(cfg)==PREVIOUS and head in cfg['config']['heads'], 'unknown motion head')
    decision = len(rows)>=9 and rows[8]['writer']!='unasked'
    need((type(dx) is int and abs(dx)<1_000_000) if decision else dx is None, 'missing or spurious decision')
    retry = abs(dx)<10_000 if decision else None
    hybrid, condition = arm.split('_')
    path = condition+('_retry' if retry else '_keep')
    expected = cfg['config']['heads'][head][path]['blocks']
    need(0 < len(rows) <= len(expected), 'unexpected number of blocks')
    for i,r in enumerate(rows):
        delegated = hybrid=='hybrid' and i < (8 if retry else 10)
        if r['writer']=='unasked':
            need(i==len(rows)-1 and not r['count'], 'missing interior call')
        elif r['writer']=='expired':
            need(i==len(rows)-1 and not r['count'] and delegated, 'unexplained expiry')
        else:
            need(r['writer']==('skill' if delegated else 'direct') and r['selected']==expected[i],
                 'wrong writer, feedback, head, or motor fault')
    return retry


def grade(s, spec, unit):
    arm,j = spec['arm'],spec['job']
    t,m = unit['trace'],unit['motion']
    need(unit['key']==m['key']==j['key'] and unit['arm']==arm and s['id']==j['pair'] and
         s['ticks']==N and s['wall_limit_ns']==LIMIT and digest(s['screen'])==j['screen']==t['screen'] and
         m['start']==digest(s['screen']['start']) and m['commands']==t['commands'] and
         m['sim_us']==14_000_000 and type(m['sim_us']) is int and len(m['delivered'])==14 and
         all(h.valid(x) for x in [m['raw'],m['states'],*m['delivered']]) and unit['replayed']==digest(m) and
         all(type(unit[k]) is int and 0<unit[k]<LIMIT for k in ('replay_ns','start_ns')),
         'unmatched replay, reset or physical clock')
    perf = audit(t,20,ARMS[arm][1] is not None)
    rows = t['rows']
    rgb = s['screen']['rgb']
    need((rows[0]['front'],rows[0]['wrist'])==(rgb['agentview'],rgb['robot0_eye_in_hand']), 'wrong initial input')
    retry = validate_path(arm,rows,unit['head'],unit['dx_um'])
    side = j['side']
    own,opposite = h.pairs.judge(s,side,m['signals'])
    flags = checks.alignment(m['signals'],side,own,s['axis'],s['screen']['start'])
    need(own['strict']==all(flags.values()),'criterion mismatch')
    return dict(pair=j['pair'],side=side,key=j['key'],arm=arm,strict=own['strict'],low_impact=own['low_impact'],
                nominal=own['nominal20'],opposite=opposite['strict'],lost_at_end=own['lost_at_end'],
                ever_lost=own['ever_lost'],gap_um=own['final_gap_um'],failed=checks.failures(flags),
                contact=own['first_target'],protected=own['first_other'] is not None,
                dx_um=unit['dx_um'],retry=retry,feedback_frames=[rows[i]['frame'] for i in (6,8)] if retry is not None else None,
                first_applied=rows[0]['first']+1 if rows[0]['count'] else None,
                first_render_ns=rows[0]['images']-rows[0]['render'],setup_ns=unit['start_ns'],clock=perf)


def compare(direct,hybrid):
    def course(unit):
        return [None if j<r['first'] else (i, j-r['first'], r['selected'])
                for i,r in enumerate(unit['trace']['rows']) for j in range(r['frame'],r['first']+r['count'])]
    a,b = [u['trace']['rows'] for u in (direct,hybrid)]
    need(a[0]['packet']==b[0]['packet'] and direct['head']==hybrid['head'], 'unmatched first input or head')
    first = None
    for k,(x,y) in enumerate(zip(course(direct),course(hybrid),strict=True),1):
        if x!=y:
            first = dict(tick=k,reason='hold' if None in (x,y) else 'proposal')
            break
    same = direct['motion']['commands']==hybrid['motion']['commands']
    if first is None:
        need(same, 'command path changed without scheduling or proposal divergence')
    if same:
        need(all(direct['motion'][k]==hybrid['motion'][k] for k in ('states','signals','raw')),
             'physics diverged on identical controls')
    return dict(first_schedule_difference=first, equal_commands=same,
                equal_proposals=len(a)==len(b) and all(x['selected']==y['selected'] for x,y in zip(a,b)),
                equal_feedback=len(a)>8 and len(b)>8 and a[8]['packet']==b[8]['packet'])


def summarize(rows):
    keys = {(r['arm'],r['pair'],r['side']) for r in rows}
    ids = {r['pair'] for r in rows}
    need(rows and len(keys)==len(rows)==len({r['key'] for r in rows}) and
         keys=={(a,i,j) for a in ARMS for i in ids for j in (0,1)}, 'incomplete or duplicate panel')
    result = {}
    for arm in ARMS:
        part = [r for r in rows if r['arm']==arm]
        clocks = [r['clock'] for r in part]
        result[arm] = dict(n=len(part), both=sum(all(r['strict'] for r in part if r['pair']==p) for p in ids),
                           decisions=sum(r['retry'] is not None for r in part),retries=sum(r['retry'] is True for r in part),
                           pending=dict(sum((Counter(a['pending']) for a in clocks),Counter())),
                           min_slack_ns=min(c['min_slack_ns'] for c in clocks),
                           **{k:sum(r[k] for r in part) for k in ('strict','low_impact','nominal','opposite','ever_lost','protected')},
                           **{k:sum(c[k] for c in clocks) for k in ('holds','returns','skill','direct','acquired_images','shared_images')})
    return result


def assess(cat, plan, phase, doc):
    t = authorize(plan,phase)
    need(doc['ticket']==digest(t), 'unbound evidence')
    s, = h.pairs.select(cat,[PHASES[phase]])
    groups, rows, path = {}, [], []
    for spec,u in zip(plan['batches'][phase],doc['units'],strict=True):
        r = grade(s,spec,u)
        rows.append(r)
        groups[r['arm'],r['side']] = u
    cells = summarize(rows)
    for j in (0,1):
        for c in ('clean','stall'):
            path.append(dict(pair=s['id'],side=j,condition=c,**compare(groups['direct_'+c,j],groups['hybrid_'+c,j])))
    return dict(rows=rows,cells=cells,comparisons=path,old_pace_score=None,live_vlm_calls=0)


def check(cat,plan,phase):
    data = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(data)
    need(data==(canonical(doc)+'\n').encode('ascii'), 'bad evidence encoding')
    report = assess(cat,plan,phase,doc)
    need(dict(evidence=digest(doc),report=digest(report))==read(HERE/(phase+'.seal.json')), 'invalid seal')
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--store',type=Path)
    cli.add_argument('--actor',type=Path)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--prepare',type=Path,metavar='FITTED')
    how.add_argument('--release',choices=PHASES)
    how.add_argument('--verify',choices=(*PHASES,'both'))
    args = cli.parse_args()
    cat = h.catalog(args.archive)
    if args.prepare:
        prepare(cat,args.store.resolve(strict=True),args.actor.resolve(),args.prepare)
    plan = locked(cat)
    print('plan',digest(plan))
    if args.release:
        if args.release=='rest':
            check(cat,plan,'pilot')
        t = ticket(plan,args.release)
        actor_check(args.actor.resolve(strict=True),plan)
        need(not (args.store/'STOP').exists() and args.store.is_dir() and
             all(not (args.store/r['job']['key']).exists() for r in plan['batches'][args.release]), 'spent or stopped')
        save(HERE/(args.release+'.release.json'),t)
        print('proposed release',digest(t))
    if args.verify:
        reports = [check(cat,plan,k) for k in (PHASES if args.verify=='both' else [args.verify])]
        print(canonical(summarize([r for part in reports for r in part['rows']])))
        print('report',digest(reports))
