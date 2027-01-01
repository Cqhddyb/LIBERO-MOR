"""Freeze and score unequal native RUA proposals on complete Atlas lift quartets."""
import argparse
from collections import Counter
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import vla_diag_rua_lift as lift
import vla_diag_rua_load_window as window
from vla_diag_rua_lift import canonical, digest, need, pairs, read, save, sha, source, task, valid, view

VERSION = 'atlas-lift-mixed-horizons-v1'
STRIDE = 10  # Physics witness intervals only. Deliberately independent of both action horizons.
N = task.TICKS


def host_pin():
    return digest([lift.host_pin(), source(Path(__file__)), source(Path(window.__file__)),
                   source(SCRIPTS/'vla_diag_rua_mixed_runtime.py'), source(SCRIPTS/'vla_diag_rua_native_window.py'),
                   source(SCRIPTS/'vla_diag_rua_preflight.py')])


def freeze(cat, ids, upper, skill, config, direct, motor):
    need((skill is None) == (motor is None) and
         all(type(h) is int and 1 <= h <= 20 for h in ([direct] if motor is None else [direct, motor])),
         'invalid width or missing skill')
    # One canonical legacy identity per participant and input, regardless of writer or block widths.
    p = lift.freeze(cat, ids, upper, skill, config, 1)
    return dict(p, protocol=VERSION, host=host_pin(), actor=dict(upper=upper, skill=skill, config=config,
                                                                direct=direct, motor=motor))


def check_plan(cat, p, pin):
    need(digest(p) == pin and canonical(p) == canonical(freeze(cat, p['ids'], **p['actor'])), 'plan drift')


def aliases(actor, job):
    bits = {k:actor[k] for k in ('upper','skill','config')}
    return [digest([task.VERSION, dict(bits,chunk=h), job['request']]) for h in range(1,21) if N % h == 0]


def bound(block):
    return {k:block[k] for k in ('at','used','writer','proposal','applied','axes','grip')}


def segment(data):
    need(len(data) > 0 and len(data)%28 == 0, 'invalid action segment')
    return dict(applied=sha(data), axes=sha(b''.join(data[i:i+24] for i in range(0,len(data),28))),
                grip=sha(b''.join(data[i+24:i+28] for i in range(0,len(data),28))))


def rhythm(actor, trace, record):
    """Reconstruct the schedule from actual deliveries, not call index times a nominal width."""
    blocks = trace['blocks']
    need(type(blocks) is list and 0 < len(blocks) <= N, 'no proposal history')
    grants, counts = [], Counter(direct_ticks=0, skill_ticks=0, direct_blocks=0, skill_blocks=0, discarded=0)
    at = up = low = 0
    for b in blocks:
        need(set(b) == {'at','writer','used','upper_ns','skill_ns','packet','skill_packet',
                        'proposal','selected','applied','axes','grip'}, 'wrong dispatch fields')
        writer = b['writer']
        delegated = writer == 'skill'
        h = actor['motor' if delegated else 'direct']
        need(writer in ('skill','direct') and h is not None and type(b['at']) is int and b['at'] == at < N and
             type(b['used']) is int and b['used'] == min(h,N-at), 'unauthorized writer, stale or padded proposal')
        n = b['used']
        need(all(valid(b[k]) for k in ('packet','proposal','applied','axes','grip')) and
             b['skill_packet'] == (b['packet'] if delegated else None) and b['selected'] == b['applied'] and
             (n < h or b['proposal'] == b['applied']), 'altered packet or delivery')
        need(type(b['upper_ns']) is int and b['upper_ns'] > 0 and type(b['skill_ns']) is int and
             b['skill_ns'] >= 0 and (b['skill_ns'] > 0) == delegated, 'invalid policy wait')
        up += b['upper_ns']
        low += b['skill_ns']
        counts[writer+'_ticks'] += n
        counts[writer+'_blocks'] += 1
        counts['discarded'] += h-n
        if delegated:
            grants.append(dict(start=at, limit=at+n, end=at+n, reason='completed', returned=True,
                               remaining=N-at-n, physical_can_act=at+n < N))
        at += n
    need(at == N and canonical(trace['grants']) == canonical(grants), 'missing tick or false return')
    n, g = len(blocks), len(grants)
    c = trace['camera']
    need(type(c['ns']) is int and c['ns'] > 0 and canonical(c) == canonical(dict(
        requests=2*(n+g), captures=2*n, hits=2*g, ns=c['ns'])), 'camera read or reuse mismatch')
    wall = record['wall_ns']
    other = wall-up-low-c['ns']
    need(other > 0 and record['wait_ns'] == up+low, 'missing or double-counted time')
    return dict(counts, episodes=1, ticks=N, blocks=n, returned=g, terminal=int(blocks[-1]['writer']=='skill'),
                actionable=sum(x['physical_can_act'] for x in grants), reads=c['requests'], captures=c['captures'],
                hits=c['hits'], camera_ns=c['ns'], upper_ns=up, skill_ns=low, wait_ns=up+low, other_ns=other,
                wall_ns=wall, sim_ns=record['sim_us']*1000, wall_minus_sim_ns=wall-record['sim_us']*1000)


def motion(s, unit):
    # Same independent physical witness format as 439, over invariant 10-tick slices.
    tr = dict(unit['trace'], blocks=unit['slices'])
    return lift.contact.host.motion(s, unit['record'], tr)


def proof(s, unit):
    return digest([digest(motion(s,unit)), unit['slices'], [bound(b) for b in unit['trace']['blocks']]])


def audit(s, actor, job, unit):
    need(set(unit) == {'record','first','trace','slices','attested'}, 'wrong fields')
    r, tr, first = unit['record'], unit['trace'], unit['first']
    need(set(r) == {'binding','signals','wall_ns','wait_ns','sim_us'} and canonical(r['binding']) == canonical(job)
         and all(type(r[k]) is int for k in ('wall_ns','wait_ns','sim_us')) and r['sim_us'] == 14000000
         and 0 < r['wait_ns'] < r['wall_ns'] < task.WALL_NS, 'binding or clock mismatch')
    need(view.verify(first, job['key'], job['screen'], digest(first))['admitted'] and
         first['reference'] == view.project(s['screen']) == first['observed'], 'unmatched first exposure')
    need(set(tr) == {'screen','commands','states','raw','blocks','camera','grants','replayed','replay_ns'} and
         tr['screen'] == job['screen'] and all(valid(tr[k]) for k in ('commands','states','raw')) and
         type(tr['replay_ns']) is int and 0 < tr['replay_ns'] < task.WALL_NS, 'wrong physical trace')
    counts = rhythm(actor,tr,r)
    need(type(unit['slices']) is list and len(unit['slices'])*STRIDE == N and
         all(set(x) == {'applied','axes','grip','state','contacts'} and all(map(valid,x.values()))
             for x in unit['slices']) and tr['replayed'] == digest(motion(s,unit)) and
         unit['attested'] == proof(s,unit), 'wrong independent replay or unbound segmentation')
    counts.update(replays=1, replay_ns=tr['replay_ns'])
    signals, role = r['signals'], job['role']
    grade = lift.judge(signals,role)
    # Expand only for the existing physical-time window judge. Never invent one grant per tick.
    ticks = [b for b in tr['blocks'] for _ in range(b['used'])]
    events = window.events(signals,role,ticks,1)
    returns = []
    for b in tr['blocks']:
        if b['writer'] != 'skill':
            continue
        t = b['at']+b['used']
        loaded = lift.load(signals[t-1],role//2)
        returns.append(dict(end=t, next=ticks[t]['writer'] if t < N else 'budget_end', loaded=loaded,
                            no_longer_loaded_next=not lift.load(signals[t],role//2) if loaded and t < N else None))
    need([e['last_skill_tick'] for e in events] == [h['end'] for h in returns if h['loaded'] and h['next']=='direct'],
         'window attribution error')
    counts['redelegated'] = sum(h['next']=='skill' for h in returns)
    return dict(quartet=s['id'],role=role,meaning=s['meanings'][role],grade=grade,transport=counts,
                handbacks=returns,events=events)


def verify(cat, plan, pin, evidence, seal):
    check_plan(cat,plan,pin)
    need(set(evidence) == {'plan','units'} and evidence['plan'] == pin and digest(evidence) == seal and
         type(evidence['units']) is list and len(evidence['units']) == len(plan['jobs']), 'missing role or wrong seal')
    starts = {s['id']:s for s in cat['starts']}
    rows, total = [], Counter()
    for job, unit in zip(plan['jobs'], evidence['units'], strict=True):
        r = audit(starts[job['quartet']],plan['actor'],job,unit)
        rows.append(r)
        total.update(r['transport'])
    card = lift.summarize(rows)
    need(card['returned'] == total['returned'] == total['terminal']+total['redelegated']+card['next_direct'],
         'hand-back balance')
    return dict(protocol=VERSION, pin=pin, seal=seal, certified=False, card=card, transport=dict(total),
                window=window.summary([e for r in rows for e in r['events']]), rows=rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest='op',required=True)
    for name in ('freeze','preflight','run','score'):
        p = subs.add_parser(name)
        p.add_argument('--plan',type=Path,required=True)
        if name == 'freeze':
            scope = p.add_mutually_exclusive_group(required=True)
            scope.add_argument('--quartet',action='append')
            scope.add_argument('--all',action='store_true')
            p.add_argument('--direct-width',type=int,required=True)
            p.add_argument('--skill-width',type=int)
            p.add_argument('--config',required=True)
        else:
            p.add_argument('--pin',required=True)
        if name == 'score':
            p.add_argument('--evidence',type=Path,required=True)
            p.add_argument('--seal',required=True)
        else:
            p.add_argument('--upper',type=Path,required=True)
            p.add_argument('--skill',type=Path)
            if name != 'freeze':
                p.add_argument('--store',type=Path,required=True)
                p.add_argument('--asset',type=Path)
    a = cli.parse_args()
    cat = lift.catalog()
    if a.op == 'freeze':
        p = freeze(cat,a.quartet,source(a.upper),source(a.skill) if a.skill else None,a.config,a.direct_width,a.skill_width)
        save(a.plan,p)
        print(digest(p),len(p['jobs']))
        return
    p = read(a.plan)
    if a.op == 'score':
        ev = lift.ref.ref.read(a.evidence) if a.evidence.suffix == '.gz' else read(a.evidence)
        print(canonical(verify(cat,p,a.pin,ev,a.seal)))
        return
    import vla_diag_rua_mixed_runtime as rt
    (rt.dispatch if a.op == 'run' else rt.preflight)(cat,p,a.pin,a.store,a.upper,a.skill,a.asset)


if __name__ == '__main__':
    main()
