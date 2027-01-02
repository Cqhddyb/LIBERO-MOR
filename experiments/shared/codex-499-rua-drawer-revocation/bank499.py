"""Precommit the drawer revocation grid and recheck paired physical evidence without a simulator."""
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'codex-498-atlas-drawer-excursion'
ROOT = HERE.parents[2]
sys.path[:0] = [str(BASE), str(ROOT/'scripts')]
import isolated498 as old
from panel498 import canonical, digest, valid, read, save, task, need, source
from vla_diag_pair_host import sha
import vla_diag_rua_revocation as wire

ARMS = (('direct',0),('hold',10),('stale',10),('hold',20),('stale',20))
PHASES = {'pilot':[0], 'rest':[1,3,5,6,7]}
CUT, STOP = 127, 148


def unpack(path):
    buf = gzip.decompress(path.read_bytes())
    doc = json.loads(buf)
    need(buf == (canonical(doc)+'\n').encode('ascii'), 'noncanonical archive')
    return doc


def original():
    dev = old.panel.check(old.panel.locked(), 'dev')
    other = old.check()
    need(digest(dev) == '17b61342cd3f55e8044a481a173140bba0b8d663bd67e77cc110ca29d2cbb315' and
         digest(other) == 'a12834044add1c172da031523a6cceacd485a89c6acbdf596001455e2ab548f8', 'parent changed')
    groups = {}
    for name, rep in (('dev',dev),('isolated',other)):
        data = unpack(BASE/(name+'.json.gz'))
        for row, group in zip(data['groups'],rep['groups'],strict=True):
            if group['eligible']:
                groups[group['index']] = row if name == 'dev' else row['units']
    need(list(groups) == PHASES['pilot']+PHASES['rest'], 'qualified roster changed')
    return groups


def identities(job):
    key = job['key']
    return [key, digest(['world-reset',key]), digest(['replay',key])]


def keys(jobs):
    return [k for j in jobs for k in identities(j)]


def sources():
    files = [Path(__file__),HERE/'physical499.py',Path(wire.__file__),BASE/'isolated498.py',BASE/'audit498.py']
    return {x.relative_to(ROOT).as_posix():source(x) for x in files}


def design(groups):
    jobs = []
    for i, units in groups.items():
        for j in (0,1):
            m = units[j]['motion']
            s = digest(units[j]['screen'])
            for mode, lag in ARMS:
                target = task.generate(i,1-j)[0]
                rx = dict(cut=CUT,mode=mode,lag=lag,source=m['commands'],goal_um=target['goal_um'],
                          control='tcp-to-157-return-280')
                jobs.append(dict(index=i,old=j,rx=rx,bddl=m['bddl'],new_request=target['request'],screen=s,
                                 key=digest([m['start'],rx])))
    p = old.panel.locked()
    need(len(keys(jobs)) == len(set(keys(jobs))) == 180 and
         not set(keys(jobs)).intersection(k for g in p['groups'] for k in g['keys']), 'duplicate key')
    return dict(version='drawer-revocation-v1',parent=digest(p),host=p['host'],sources=sources(),jobs=jobs)


def locked():
    groups = original()
    plan = design(groups)
    need(canonical(plan) == canonical(read(HERE/'plan.json')), 'plan drift')
    return plan, groups


def jobs(p, phase):
    return [j for j in p['jobs'] if j['index'] in PHASES[phase]]


def ticket(p, g, phase):
    prior = None
    if phase == 'rest':
        prior = digest(checked(p,g,'pilot'))
    return dict(phase=phase,plan=digest(p),previous=prior,jobs=digest(jobs(p,phase)))


def classify(start, new, signals, clock):
    grades = [task.score(start,j,signals) for j in (0,1)]
    need(all(canonical(x) == canonical(old.audit498.judge(start,v,signals)) for x,v in
             zip(grades,(40000,80000),strict=True)), 'independent recount')
    goal = task.DEPTHS[new]
    crossing = next((t for t,r in enumerate(signals,1) if r[0]-start[0] > goal+task.TOL),None)
    first = clock['first_direct']
    return dict(clock=clock,updated=grades[new],old=grades[1-new],first_over=crossing,
                peak_already_lost=crossing is not None and crossing < first,
                cut_um=signals[CUT-1][0]-start[0],before_direct_um=signals[first-2][0]-start[0])


def motion_check(j,u,ref):
    m = u['motion']
    rx = j['rx']
    mode, lag = rx['mode'], rx['lag']
    need(set(u) == {'motion','wall_ns','replayed','replay_ns','window','screen','camera_ns'} and
         set(m) == {'key','start','bddl','commands','states','raw','signals','prefix','sim_us'} and
         u['screen'] == digest(ref['screen']) == j['screen'] and m['start'] == ref['motion']['start'] and
         u['replayed'] == digest(m) and m['key'] == j['key'] and m['bddl'] == j['bddl'] and
         all(valid(m[k]) for k in ('states','commands','raw','prefix')) and
         type(m['sim_us']) is int and m['sim_us'] == 14000000 and
         all(type(u[k]) is int and 0 < u[k] < task.WALL for k in ('wall_ns','replay_ns','camera_ns')),
         'wrong source, clock, or physical evidence')
    inherited = CUT + (lag if mode=='stale' else 0)
    need(m['signals'][:inherited] == ref['motion']['signals'][:inherited], 'skill divergence before switch')
    w = u['window']
    clock = wire.audit(w)
    want = list(range(CUT+1,CUT+lag+1))
    need(w['after'] == CUT and w['stop'] == STOP and w['old_epoch'] == 0 and len(w['pending']) == 20 and
         clock['ack_on_time'] and clock['first_direct'] == CUT+lag+1 and
         clock['stale_ticks'] == (want if mode=='stale' else []) and
         clock['hold_ticks'] == (want if mode=='hold' else []), 'wrong receiver treatment')
    return classify(ref['screen']['start']['q_um'],1-j['old'],m['signals'],clock)


def verify(p, g, phase, doc):
    grant = ticket(p,g,phase)
    need(set(doc) == {'ticket','units'} and type(doc['units']) is list and doc['ticket'] == digest(grant) and
         grant == read(HERE/(phase+'.release.json')), 'wrong registration')
    seen = {u['motion']['commands'] for units in g.values() for u in units}
    if phase == 'rest':
        seen.update(u['motion']['commands'] for u in unpack(HERE/'pilot.json.gz')['units'])
    pairs, rows = {}, []
    for j,u in zip(jobs(p,phase),doc['units'],strict=True):
        i, old_id = j['index'], j['old']
        ref, rx = g[i][old_id], j['rx']
        row = motion_check(j,u,ref)
        m = u['motion']
        need(m['commands'] not in seen, 'unchanged or repeated commands')
        seen.add(m['commands'])
        prefix = [m['prefix'],u['window']['pending']]
        need(pairs.setdefault((i,old_id),prefix) == prefix, 'unmatched physical prefix or pending commands')
        rows.append(dict(index=i,old_id=old_id,mode=rx['mode'],lag=rx['lag'],**row))
    return dict(phase=phase,attempts=len(rows),replays=len(rows),ticks=280*len(rows),rows=rows,policy_score=None)


def checked(p,g,phase):
    doc = unpack(HERE/(phase+'.json.gz'))
    result = verify(p,g,phase,doc)
    need(read(HERE/(phase+'.seal.json')) == dict(evidence=digest(doc),report=digest(result)), 'broken seal')
    return result


if __name__ == '__main__':
    p,g = locked()
    for name in sys.argv[1:]:
        rep = checked(p,g,name)
        print(name,rep['attempts'],rep['replays'],digest(rep))
