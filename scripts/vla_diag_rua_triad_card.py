"""Audit an entire measured Direct / Skill / Hybrid panel (stdlib, Python >=3.10).

Only the trusted host sees reset metadata or calls project_trial. The reader
checks consistency; it does not treat a participant's JSON as attestation.
"""
import argparse
from functools import lru_cache
import gzip
from itertools import permutations
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / 'experiments/shared'
sys.path[:0] = [str(ROOT/'scripts'), str(SHARED/'codex-373-atlas-distractor-alignment')]
import read373 as scene
from read373 import encode, need, pin, sha, task
from plan367 import valid

SCHEMA = 'one-look-authority-triad-v1'
QUAL = '7a1630340ecae639880c2546168690a5292de3d3b000bf990df7442d285bcbf3'
MODES = ('direct', 'skill', 'hybrid')
COMPARISONS = (('direct', 'hybrid'), ('direct', 'skill'), ('skill', 'hybrid'))
ORDERS = tuple(permutations(MODES))
RESETS = (0, 12, *range(1, 12), 13, 14, 15)
N = task.TICKS
SIM_US = 14_000_000
CLOCK = ('control', 'capture', 'brain_wait', 'skill_wait', 'dispatch', 'brain_compute', 'skill_compute', 'replay')


@lru_cache(None)
def references():
    records, stats = scene.all_docs()
    need(pin(stats) == QUAL and stats['eligible'] == list(range(16)), 'changed 373 qualification')
    return records


def manifest(policy, *, original=None):
    """Freeze externally before collection. The published run has its own prior keys."""
    need(valid(policy), 'need SHA-256 of policy specification')
    roster = []
    for i in RESETS:
        for j in (0, 1):
            request = scene.group(i)['requests'][j]
            ref = references()[i]['screens'][j]
            order = list(ORDERS[(2*i+j) % 6])
            keys = [pin([SCHEMA, policy, request, side]) if original is None else original.key(i, j, side)
                    for side in order]
            roster.append(dict(index=i, role=j, request=request, front=ref['rgb']['agentview'],
                               start=pin(ref['start']), order=order, keys=keys))
    need(len({k for item in roster for k in item['keys']}) == 96, 'duplicate trial identity')
    return dict(schema=SCHEMA, source='host' if original is None else '374', qualification=QUAL,
                policy=policy, roster=roster, hz=20, ticks=N, wall_ns=task.WALL_NS, reads=1,
                action='osc7-le-f32', packet='eef-x-um-i32le|ascii|LF|rgb8-256',
                return_rule='z-um-min180-rise100000-from223-cap255', attempts=1)


def entry(plan, index, role):
    need(type(index) is type(role) is int and index in RESETS and role in (0, 1), 'bad reset/role')
    return plan['roster'][2*RESETS.index(index)+role]


def authority(mode, requested, z):
    """z[t] is measured BEFORE tick t. A compulsory return wins a tie at 255."""
    need(mode in MODES and type(requested) is bool and type(z) is list and len(z) == N and
         all(type(v) is int and abs(v) < 3_000_000 for v in z), 'bad feedback trace')
    if mode == 'skill':
        return N, None
    if mode == 'direct' or not requested:
        return 0, None
    for t in range(223, 255):
        if z[t] - min(z[180:t+1]) >= 100_000:
            return t, 'rise'
    return 255, 'cap'


def check_clock(c):
    need(type(c) is dict and set(c) == set(CLOCK) and all(type(v) is int and v > 0 for v in c.values()),
         'missing cost or wrong clock units')
    need(c['control'] == sum(c[k] for k in CLOCK[1:5]) < task.WALL_NS and c['replay'] < task.WALL_NS and
         c['brain_compute'] <= c['brain_wait'] and c['skill_compute'] <= c['skill_wait'],
         'unpaid wait, double counting or expired budget')


def inspect_actions(owners, proposals, applied):
    """Check actual native step bytes; even a sign-bit change in zero is not equal."""
    need(type(owners) is str and len(owners) == N and set(owners) <= {'B', 'S'} and
         type(proposals) in (list, tuple) and len(proposals) == 2, 'unknown owner or missing proposal')
    width = struct.calcsize('<7f')
    for data in (*proposals, applied):
        need(type(data) is bytes and len(data) == N*width and
             all(-1 <= value <= 1 for value, in struct.iter_unpack('<f', data)), 'invalid native action')
    delta = []
    for t, writer in enumerate(owners):
        part = slice(t*width, (t+1)*width)
        need(applied[part] == proposals[int(writer == 'S')][part], 'unauthorized native write')
        if proposals[0][part] != proposals[1][part]:
            delta.append(t)
    return [sha(p) for p in proposals], delta


def project_trial(plan, index, role, mode, *, front, reads, x, received, proposals, slots, requested,
                  owners, clock, applied, z, chain, motion, replayed):
    """Export a compact receipt after an independent physical replay, never a prediction.

    received: each worker's actual ingress bytes. replayed: [x, z, motion] from
    a different process. chain: 280 hashes of post-step physical states.
    """
    item = entry(plan, index, role)
    need(plan['source'] == 'host' and type(front) is bytes and len(front) == 256*256*3 and
         sha(front) == item['front'] and type(x) is int and abs(x) < 3_000_000, 'wrong camera or x')
    text = task.generate(index, role)[0]['instruction']
    packet = struct.pack('<i', x) + text.encode('ascii') + b'\n' + front
    need(len(received) == 2 and all(type(r) is bytes and r == packet for r in received), 'different payload')
    offers, delta = inspect_actions(owners, proposals, applied)
    need(motion['commands'] == sha(applied) and type(replayed) is list and len(replayed) == 3 and
         replayed[2] is not motion and replayed[1] is not z and encode(replayed) == encode([x, z, motion]),
         'dispatch or independent replay mismatch')
    row = dict(mode=mode, policy=plan['policy'], request=item['request'], front=sha(front), reads=reads,
               x=x, packets=[sha(r) for r in received], offers=offers, delta=delta, slots=list(slots),
               requested=requested, owners=owners, clock=clock, z=z, chain=chain, motion=motion, replay=pin(replayed))
    evaluate(row, mode, item, plan['policy'])
    return row


def evaluate(r, mode, item, policy):
    fields = {'mode','policy','request','front','reads','x','packets','offers','delta','slots',
              'requested','owners','clock','z','chain','motion','replay'}
    need(type(r) is dict and set(r) == fields and r['mode'] == mode and r['policy'] == policy and
         r['request'] == item['request'] and r['front'] == item['front'] and type(r['reads']) is int and
         r['reads'] == 1 and type(r['x']) is int and abs(r['x']) < 3_000_000, 'trial or acquisition drift')
    for k in ('packets', 'offers', 'slots'):
        need(type(r[k]) is list and len(r[k]) == 2, 'two endpoints required')
    need(all(valid(h) for h in r['packets']+r['offers']) and r['packets'][0] == r['packets'][1] and
         all(v is None or type(v) is int and 0 <= v < 4 for v in r['slots']), 'bad inputs, proposals or slots')
    check_clock(r['clock'])
    cut, reason = authority(mode, r['requested'], r['z'])
    need(r['owners'] == 'S'*cut + 'B'*(N-cut), 'unauthorized grant or missing return')
    delta = r['delta']
    d, s = r['offers']
    need(type(delta) is list and all(type(v) is int and 0 <= v < N for v in delta) and
         delta == sorted(set(delta)) and bool(delta) == (d != s), 'invalid per-step differences')
    m, chain = r['motion'], r['chain']
    key = item['keys'][item['order'].index(mode)]
    need(type(m) is dict and set(m) == {'key','start','states','commands','signals','raw','sim_us'} and
         m['key'] == key and m['start'] == item['start'] and type(m['sim_us']) is int and m['sim_us'] == SIM_US
         and all(valid(m[k]) for k in ('commands','states','raw')) and type(chain) is list and len(chain) == N
         and all(valid(v) for v in chain) and pin(chain) == m['states'] and r['replay'] == pin([r['x'],r['z'],m]),
         'reset, clock, state chain or replay mismatch')
    need((m['commands'] != d) == any(t < cut for t in delta) and
         (m['commands'] != s) == any(t >= cut for t in delta), 'wrong realized splice')
    i, j = item['index'], item['role']
    gap = references()[i]['screens'][j]['start']['gap_um']
    score, swapped = (task.score(m['signals'], gap, role) for role in (j, 1-j))
    return dict(strict=score['strict'], low_impact=score['low_impact'], swapped=swapped['strict'],
                relation=score['relation20'], released=score['released20'], safe=score['safe'],
                first_target=score['first_target'], first_strict=score['first_strict20'],
                touched=score['first_target'] is not None, protected=score['other_ticks'] > 0,
                other_ticks=score['other_ticks'], lost=score['lost_at_end'], ever_lost=score['ever_lost'],
                selected=r['slots'][int(cut > 0)], writer_ticks=cut, reason=reason,
                contact_before_return=bool(m['signals'][cut-1][12]) if reason else None, clock=r['clock'])


def contrast(left, right, a, b):
    writers = [t for t in range(N) if left['owners'][t] != right['owners'][t]]
    changed = sorted(set(writers).intersection(left['delta']))
    first = changed[0] if changed else N
    u, v = left['motion'], right['motion']
    need((u['commands'] != v['commands']) == bool(changed) and left['z'][:first+1] == right['z'][:first+1] and
         left['chain'][:first] == right['chain'][:first] and u['signals'][:first] == v['signals'][:first],
         'drift before first different action')
    if not changed:
        need(encode(dict(u,key='')) == encode(dict(v,key='')), 'same actions, different physics')
    known = a['matched'] is not None and b['matched'] is not None
    return dict(writer_ticks=len(writers), changed_ticks=len(changed), first_change=first if changed else None,
                slot_pair=known, corrected=known and not a['matched'] and b['matched'],
                regressed=known and a['matched'] and not b['matched'],
                transition=('kept' if b['strict'] else 'lost') if a['strict'] else
                           ('gained' if b['strict'] else 'neither'))


def pair_name(a, b):
    return a+'_to_'+b


def recount(doc, plan_pin, seal, *, original=None):
    need(type(doc) is dict and set(doc) == {'plan','trials'} and pin(doc) == seal and
         pin(doc['plan']) == plan_pin, 'incorrect independent plan or seal')
    plan = doc['plan']
    policy = plan['policy']
    need(encode(manifest(policy, original=original)) == encode(plan) and type(doc['trials']) is list and
         len(doc['trials']) == 96, 'changed roster or missing trials')
    rows, sensors, inputs = [], {}, {}
    for k, item in enumerate(plan['roster']):
        i, j = item['index'], item['role']
        jobs = dict(zip(item['order'], doc['trials'][3*k:3*k+3], strict=True))
        scores = {m:evaluate(jobs[m], m, item, policy) for m in MODES}
        for field in ('x','packets','offers','delta','slots','requested'):
            need(len({pin(r[field]) for r in jobs.values()}) == 1, 'arm-dependent '+field)
        r = jobs['direct']
        sense = r['x'], r['z'][0]
        need(all(sensors.setdefault(i, sense) == (v['x'],v['z'][0]) for v in jobs.values()), 'changed reset')
        job = task.generate(i, j)[0]
        identity = (item['front'], job['instruction'], r['x'])
        need(inputs.setdefault(r['packets'][0], identity) == identity, 'reused input digest')
        target = job['semantic'][0]
        x, y, _ = job['zones_mm']['slot_'+target]
        truth = 2*(y > 0) + (x > -125)
        for v in scores.values():
            v['matched'] = v['selected'] == truth if v['selected'] is not None else None
        pairs = {pair_name(a,b): contrast(jobs[a], jobs[b], scores[a], scores[b]) for a,b in COMPARISONS}
        rows.append(dict(index=i, role=j, request=item['request'], surface=job['room'], graph=job['graph'],
                         target=target, truth=truth, requested=r['requested'], modes=scores, pairs=pairs))
    return rows


def load_projection(path):
    def unique(items):
        obj = dict(items)
        need(len(obj) == len(items), 'duplicate JSON field')
        return obj
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == '.gz' else raw, object_pairs_hook=unique)


def main():
    from vla_diag_rua_triad_report import report, products
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--register', metavar='POLICY_SHA256', help='print full host manifest, digest on stderr')
    source.add_argument('--ledger', type=Path, help='completed host projection; needs --plan and --seal')
    source.add_argument('--example', action='store_true', help='closed, complete 374 only')
    parser.add_argument('--plan')
    parser.add_argument('--seal')
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument('--out', type=Path)
    destination.add_argument('--verify', type=Path)
    opt = parser.parse_args()
    if not opt.ledger:
        need(opt.plan is None and opt.seal is None, 'external pins only with --ledger')
    if opt.register is not None:
        need(not (opt.out or opt.verify), 'registration emits no results')
        plan = manifest(opt.register)
        print(encode(plan).decode())
        print('plan', pin(plan), file=sys.stderr)
        return
    if opt.example:
        sys.path.insert(0, str(SHARED/'codex-375-rua-visual-triad-card'))
        import example375
        data, origins, native = example375.project()
        plan_pin, seal = pin(data['plan']), pin(data)
        rows = recount(data, plan_pin, seal, original=native)
        example375.compare(rows)
    else:
        need(valid(opt.plan) and valid(opt.seal), 'external host requires both pins')
        data = load_projection(opt.ledger)
        origins, plan_pin, seal = None, opt.plan, opt.seal
        rows = recount(data, plan_pin, seal)
    card = report(rows, plan_pin, seal, data['plan']['policy'], origins)
    if not (opt.out or opt.verify):
        print(json.dumps(card, indent=2, sort_keys=True))
        return
    files = products(rows, card)
    if opt.out:
        opt.out.mkdir(exist_ok=False)
        for name, raw in files.items():
            with (opt.out/name).open('xb') as stream:
                stream.write(raw)
    else:
        need({p.name for p in opt.verify.iterdir()} == set(files), 'unexpected report manifest')
        for name, raw in files.items():
            path = opt.verify/name
            need(path.is_file() and not path.is_symlink() and path.read_bytes().replace(b'\r\n', b'\n') == raw,
                 'report mismatch: '+name)
    print('plan', plan_pin, 'projection', seal, 'card', pin(card))
    print('strict', {mode:card['modes'][mode]['strict'] for mode in MODES}, 'of', len(rows))


if __name__ == '__main__':
    main()
