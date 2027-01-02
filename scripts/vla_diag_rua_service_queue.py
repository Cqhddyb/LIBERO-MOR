"""Audit three simultaneous receiver clocks. No policy scores, estimates or GPU calls."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parent
KIT = SCRIPTS.parent/'experiments/shared/codex-497-rua-service-contention'
sys.path.insert(0, str(SCRIPTS))
import vla_diag_rua_parallel_clock as bench
from vla_diag_pair_host import canonical, digest, need, read, save, source
from vla_diag_rua_tick_audit import integer, STEP, pending

PROFILES = (3, 1)
GATE = 4  # zero-based upper call, not physics tick
DELAY = 180_000_000
KINDS = ('sync', 'queue_busy', 'queue_unconfirmed', 'injected', 'worker', 'other')
BASE = '1818ad6d2ea5f1f47ad491691c74519f37031f6d1ea98e9370ceede214083c32'


def contract():
    need(digest(bench.contract()) == BASE, 'parallel receiver or fixture drift')
    return dict(schema='concurrent-upper-service-v1', slots=list(PROFILES), gated_call=GATE,
                first_owner=0, extra_ns=DELAY, base=BASE, reader=source(Path(__file__)),
                host=source(KIT/'probe497.py'), tasks=0, policy_score=None)


def span(lane, call):
    return DELAY if call == GATE and lane == 0 else bench.WAIT_NS if call == 0 and lane == 1 else 0


def intervals(c):
    """All endpoints use a common monotonic epoch. The right endpoint is excluded."""
    return {'sync': (c['join'], c['leave']), 'queue': (c['queued'], c['acquired']),
            'injected': (c['delay'], c['resume']), 'worker': (c['invoke'], c['reply'])}


def schedule(lanes, slots):
    """Verify each observation and reconcile reservations *before* counting any delays."""
    need(type(slots) is int and slots in PROFILES and len(lanes) == 3, 'wrong lane count or capacity')
    timers = ('queued','acquired','join','leave','delay','resume','invoke','reply','released')
    used = defaultdict(list)
    meet = []
    for i, lane in enumerate(lanes):
        calls = lane['calls']
        rows = [r for r in lane['trace']['rows'] if r['writer'] != 'unasked']
        need(len(rows) == len(calls) > GATE and integer(lane['origin_ns']), 'missing service call')
        for j, (r,c) in enumerate(zip(rows,calls,strict=True)):
            need(set(c) == {*timers,'slot','packet'} and all(integer(c[k]) for k in (*timers,'slot'))
                 and c['slot'] == i % slots and c['packet'] == r['packet'], 'invalid service identity')
            start, stop = (lane['origin_ns'] + r[k] for k in ('upper','answer'))
            order = list(timers)
            if j == GATE:
                meet.append((c['join'], c['leave']))
                need(c['join'] < c['leave'], 'missing barrier')
                if i:
                    order[:4] = ['join','leave','queued','acquired']
            else:
                need(c['join'] == c['leave'] == c['acquired'], 'unexpected barrier')
            stamps = [start, *(c[k] for k in order), stop]
            need(stamps == sorted(stamps) and c['acquired'] < c['released'] and
                 c['reply']-c['invoke'] >= r['upper_ns'] > 0, 'call outside the upper interval')
            inject = span(i,j)
            duration = c['resume'] - c['delay']
            need(duration >= inject if inject else duration == 0, 'wrong delay placement')
            used[c['slot']].append((c['acquired'], c['released'], i, j))
    need(max(x for x,_ in meet) <= min(x for _,x in meet), 'barrier participants never met')
    for group in used.values():
        group.sort()
        need(all(a[1] <= b[0] for a,b in zip(group, group[1:])), 'overlapping receipts for the same slot')
    return used


def category(c, t, reservations):
    for kind,(start,end) in intervals(c).items():
        if start <= t < end:
            if kind != 'queue':
                return kind
            # On this fixture a non-owner queues at its own slot. For the single-slot
            # profile this is the whole service. Never infer occupancy from wait length.
            busy = all(any(a <= t < b for a,b,_,_ in entries) for entries in reservations.values())
            return 'queue_busy' if busy else 'queue_unconfirmed'
    return 'other'


def attribute(lane, reserved, expected):
    total, burst = Counter(), Counter()
    observed = []
    for j, (r,c) in enumerate(zip(lane['trace']['rows'],lane['calls'])):
        for tick in range(r['frame']+1, r['first']+1):
            due = tick * STEP
            if pending(r, due) != 'upper':
                continue
            kind = category(c, lane['origin_ns']+due, reserved)
            total[kind] += 1
            if j == GATE:
                burst[kind] += 1
            observed.append([j,tick,kind])
    need(sum(total.values()) == expected, 'lost or invented upper holds')
    sums = {k+'_ns':sum(intervals(c)[k][1]-intervals(c)[k][0] for c in lane['calls'])
            for k in ('sync','queue','injected','worker')}
    return dict(upper_holds={k:total[k] for k in KINDS}, burst={k:burst[k] for k in KINDS},
                burst_queue_ns=lane['calls'][GATE]['acquired']-lane['calls'][GATE]['queued'],
                deadlines=observed, calls=len(lane['calls']), **sums)


def arm(data, slots):
    need(set(data)=={'slots','instances','contract'} and type(data['slots']) is int and
         data['slots']==slots, 'wrong capacity arm')
    result = bench.verify(data)
    need(result['passed'], 'unqualified receiver: do not report a partial result')
    lanes = data['instances']
    reserved = schedule(lanes, slots)
    for lane,stats in zip(lanes,result['instances'],strict=True):
        stats.update(attribute(lane, reserved, stats['pending']['upper']))
    result.update(slots=slots, peer_busy_at_burst=[x['burst']['queue_busy'] for x in result['instances'][1:]],
                  occupied_ns=[sum(b-a for a,b,_,_ in reserved[s]) for s in range(slots)])
    return result


def verify(doc):
    need(set(doc)=={'plan','arms'} and canonical(doc['plan'])==canonical(contract()), 'wrong plan')
    ans = [arm(a,s) for a,s in zip(doc['arms'],PROFILES,strict=True)]
    packets = [[v['trace']['rows'][0]['packet'] for v in a['instances']] for a in doc['arms']]
    need(packets[0] == packets[1], 'initial inputs differ')
    return dict(plan=digest(doc['plan']), arms=ans, tasks=0, policy_score=None,
                notice='Concurrent slider preflight. Occupied deadlines, not model latency or a task score.')


def text(doc):
    lines = [doc['notice'], 'slots lane holds upper sync busy unconfirmed injected worker other | burst busy, queue ms']
    for a in doc['arms']:
        for i,v in enumerate(a['instances']):
            counts = [a['slots'], i, v['holds'], v['pending']['upper'], *(v['upper_holds'][k] for k in KINDS)]
            lines.append(' '.join(map(str,counts)) + ' | {} {:.3f}'.format(v['burst']['queue_busy'],v['burst_queue_ns']/1e6))
    return '\n'.join(lines)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    choices = cli.add_mutually_exclusive_group(required=True)
    choices.add_argument('--plan',action='store_true')
    choices.add_argument('--verify',nargs=2,metavar=('FILE','SEAL'))
    choices.add_argument('--new',type=Path,metavar='UNUSED_DIRECTORY')
    cli.add_argument('--pin',help='mandatory for --new: digest from --plan')
    cli.add_argument('--stop',type=Path,help='organizer stop marker for --new')
    cli.add_argument('--text',action='store_true')
    args = cli.parse_args()
    if args.new:
        need(args.pin == digest(contract()) and args.stop is not None, 'plan or stop path not specified')
        sys.path.insert(0,str(KIT))
        from probe497 import run
        doc = run(args.new, args.stop, args.pin)
        print('SHA-256',digest(doc),flush=True)
    else:
        need(args.pin is args.stop is None, 'execution options require --new')
        if args.plan:
            print(digest(contract()))
            return
        path,seal = args.verify
        doc = read(Path(path))
        need(digest(doc)==seal, 'receipt seal mismatch')
    report = verify(doc)
    print(text(report) if args.text else canonical(report))


if __name__=='__main__':
    main()
