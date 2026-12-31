"""Host-independent recount of the ordered return experiment. Python standard library."""
import argparse
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-389-atlas-ordered-alignment'
sys.path.insert(0, str(PREV))
import read389 as base
from read389 import ROOT, encode, need, pin, read, save, sha, task, valid
import vla_diag_rua_post_return as path

PILOT = '906cec441c39f1105ca2993ef725be26d990329ad0e5ed5e54ce259606b757ef'
PHASES = {'dev':0, 'confirm':31}
CLEAN = 'native-servo'
FAULTS = {CLEAN:None, 'first-play':140, 'first-servo':140, 'second-play':420, 'second-servo':420}


def parent():
    doc = base.verify('pilot')
    need(pin(doc) == PILOT and doc['summary']['eligible'] == [0,31], 'unverified parent')
    return {r['index']:r for r in doc['records']}


def plan():
    data = parent()
    paths = [HERE/'read391.py', HERE/'run391.py', ROOT/'experiments/shared/codex-022/bridge_v2.py']
    paths += [ROOT/'scripts'/('vla_diag_'+s+'.py') for s in
              ('atlas_rua','rua_hybrid','rua_deadline','rua_declaration','rua_fixture','rua_post_return')]
    groups = {}
    for phase, i in PHASES.items():
        rows = []
        for j in (0,1):
            src = data[i]['arms'][j]
            req = base.group(i)['requests'][j]
            arms = list(FAULTS)[1:]
            k = 2*int(i==31)+j
            for arm in [CLEAN]+arms[k:]+arms[:k]:
                key = pin([path.VERSION, req, src['motion']['commands'], arm])
                rows.append(dict(index=i, first=j, request=req, original=src['motion']['commands'],
                                 arm=arm, fault=FAULTS[arm], key=key))
        groups[phase] = rows
    need(len({j['key'] for rows in groups.values() for j in rows}) == 20, 'repeated key')
    return dict(version=path.VERSION, pilot=PILOT, groups=groups, frames=list(path.PHOTOS),
                handbacks=list(path.RETURNS), width=path.LENGTH, wall_ns=task.WALL_NS, ticks=task.TICKS,
                sources={p.relative_to(ROOT).as_posix():sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in paths})


def lock():
    p = plan()
    need(encode(p) == encode(read(HERE/'plan.json')), 'plan drift')
    return pin(p)


def permit(phase):
    prior = pin(verify('dev')) if phase == 'confirm' else None
    return dict(plan=lock(), phase=phase, dev=prior, rows=read(HERE/'plan.json')['groups'][phase])


def recount(r, job, parent_doc):
    need(set(r) == {'key','motion','replay_ns','replayed','host','wire','state_blocks'} and r['key'] == job['key'],
         'record key')
    meta, w, motion = r['host'], r['wire'], r['motion']
    fault, arm, j = job['fault'], job['arm'], job['first']
    path.audit(meta, fault)
    need(set(w) == {'proposed','applied','segments','changed','first_request_change','first_write_change_after'} and
         valid(w['proposed']) and valid(w['applied']) and type(w['segments']) is list and len(w['segments']) == 5 and
         all(valid(x) for x in w['segments']) and type(r['state_blocks']) is list and len(r['state_blocks']) == 5 and
         all(valid(x) for x in r['state_blocks']), 'invalid segment evidence')
    screen = parent_doc['screens'][j]
    start = screen['start']
    orig = parent_doc['arms'][j]['motion']
    need(set(motion) == set(orig) and motion['key'] == job['key'] and motion['start'] == pin(start) and
         type(motion['sim_us']) is int and motion['sim_us'] == 28000000 and
         all(valid(motion[k]) for k in ('states','raw')) and motion['commands'] == w['applied'] and
         type(motion['halves']) is list and len(motion['halves']) == 2 and all(valid(x) for x in motion['halves']) and
         r['replayed'] == pin(motion) and type(r['replay_ns']) is int and 0 < r['replay_ns'] < task.WALL_NS,
         'clock, command or replay drift')
    need(arm in FAULTS and FAULTS[arm] == fault and orig['commands'] == job['original'], 'wrong source')
    early, late = w['first_request_change'], w['first_write_change_after']
    if fault is None:
        need(encode(motion) == encode(dict(orig, key=job['key'])) and w['proposed'] == w['applied'] and
             w['changed'] == [] and early is None and late is None, 'clean Hybrid not identical to reference')
    else:
        need(type(w['changed']) is list and all(type(t) is int and fault <= t < fault+20 for t in w['changed']) and
             w['changed'] == sorted(set(w['changed'])) and (w['applied'] != w['proposed']) == bool(w['changed']),
             'wrong output mask')
        need((early is None) == (w['proposed'] == job['original']) and
             (early is None or type(early) is int and fault < early < task.TICKS) and
             (late is None or type(late) is int and fault+20 <= late < task.TICKS and early is not None and late >= early),
             'changed before feedback')
        if arm.endswith('play'):
            need(early is None and late is None, 'playback was replanned')
        need(encode(motion['signals'][:fault]) == encode(orig['signals'][:fault]), 'wrong pre-fault history')
    score = task.score(motion['signals'], start['gaps_um'], j)
    taps = [bool(motion['signals'][t-1][12] & (1 << target)) for t,target in zip(path.RETURNS, (j,1-j))]
    return dict(index=job['index'], first=j, arm=arm, key=job['key'], contact_at_return=taps,
                score=score, changed=len(w['changed']), first_request_change=early, first_write_change_after=late,
                initial_rgb_differences=sum(a != screen['rgb'][v] for a,v in zip(meta['photos'][:2],path.VIEWS)))


def compare(block):
    """Metered outputs and measured states must agree through the end of each outage."""
    native = block[CLEAN]
    pairs = {}
    for name, t, k in [('first',140,1),('second',420,3)]:
        play, live = [block[name+'-'+s] for s in ('play','servo')]
        for field in ('state_blocks','segments'):
            a,b,c = [r[field] if field == 'state_blocks' else r['wire'][field] for r in (native,play,live)]
            need(a[:k] == b[:k] and b[:k+1] == c[:k+1], 'unequal applied or state prefix')
        need(play['motion']['signals'][:t+20] == live['motion']['signals'][:t+20], 'wrong disturbance history')
        equal = play['motion']['commands'] == live['motion']['commands']
        need(equal == (live['wire']['first_write_change_after'] is None), 'changed output evidence')
        if equal:
            need(pin(dict(play['motion'],key='')) == pin(dict(live['motion'],key='')), 'identical tape drift')
        def camera_diff(a,b,end):
            return sum(x != y for n,(x,y) in enumerate(zip(a['host']['photos'],b['host']['photos'],strict=True))
                       if path.PHOTOS[n//2] <= end)
        pairs[name] = dict(clean_to_play=camera_diff(native,play,t), play_to_live=camera_diff(play,live,t+20))
    return pairs


def summarize(records, jobs, data):
    need(type(records) is list and len(records) == len(jobs) and len({x['key'] for x in records}) == len(jobs),
         'incomplete or duplicate records')
    rows = [recount(r,j,data[j['index']]) for r,j in zip(records,jobs,strict=True)]
    contrasts = []
    for k in range(0,len(jobs),5):
        block = {j['arm']:r for j,r in zip(jobs[k:k+5],records[k:k+5],strict=True)}
        photos = compare(block)
        marks = {x['arm']:x['score'] for x in rows[k:k+5]}
        for stage in ('first','second'):
            a,b = [marks[stage+'-'+kind]['strict'] for kind in ('play','servo')]
            label = ('both' if b else 'harmed') if a else ('rescued' if b else 'neither')
            contrasts.append(dict(index=jobs[k]['index'], first=jobs[k]['first'], stage=stage, result=label,
                                  pixel_differences=photos[stage]))
    keys = ('strict','low_impact','relation20','released20','ordered','premature','lost_first')
    counts = {arm:{key:sum(r['score'][key] for r in rows if r['arm'] == arm) for key in keys} for arm in FAULTS}
    return dict(evidence=pin(records), rows=rows, contrasts=contrasts, counts=counts,
                comparisons={s:dict(Counter(x['result'] for x in contrasts if x['stage'] == s))
                             for s in ('first','second')}, trials=len(records), replays=len(records),
                returns=sum(len(r['host']['grants']) for r in records),
                reads=sum(r['host']['reads'] for r in records), captures=sum(r['host']['captures'] for r in records),
                policy_runs=0)


def verify(phase):
    doc = read(HERE/(phase+'.json.gz'))
    release = permit(phase)
    need(encode(release) == encode(read(HERE/(phase+'.release.json'))) and
         set(doc) == {'permit','records','card'} and doc['permit'] == pin(release) and
         encode(doc['card']) == encode(summarize(doc['records'],release['rows'],parent())), 'record drift')
    return doc


def short(card):
    return dict(pin=pin(card), comparisons=card['comparisons'], strict={a:x['strict'] for a,x in card['counts'].items()},
                controls=card['trials'], returns=card['returns'], captures=card['captures'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_mutually_exclusive_group()
    cmd.add_argument('--freeze',action='store_true')
    cmd.add_argument('--release',choices=PHASES)
    cmd.add_argument('--verify',choices=PHASES)
    cmd.add_argument('--collect',action='store_true')
    opt = cli.parse_args()
    if opt.release:
        release = permit(opt.release)
        need(not (HERE/(opt.release+'.json.gz')).exists(), 'closed')
        save(HERE/(opt.release+'.release.json'),release)
        print('release',pin(release))
    elif opt.verify:
        print(short(verify(opt.verify)['card']))
    elif opt.collect:
        records = [r for name in PHASES for r in verify(name)['records']]
        jobs = [j for group in plan()['groups'].values() for j in group]
        print(short(summarize(records,jobs,parent())))
    else:
        if opt.freeze:
            save(HERE/'plan.json',plan())
        print('plan',lock())
