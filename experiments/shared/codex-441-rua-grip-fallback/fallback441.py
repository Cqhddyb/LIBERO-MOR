"""Explicit positive control on a known loaded start. The original trajectory is never issued."""
import argparse
import gzip
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT/'scripts')]
import vla_diag_rua_lift as host
import vla_diag_rua_lift_runtime as rt
from vla_diag_rua_lift import need, ref, sha, canonical, read, save, digest, source

MODES = ('keep', 'open')
ORDER = HERE/'release.json'
TARGET = '438-14'


def adapter(name):
    need(name in (*MODES, 'skill'), 'wrong route')
    text = (HERE/'fixture.py').read_text(encoding='utf8')
    return text.replace("PATH = 'template'", f'PATH = {name!r}').encode('ascii')


def patch(tape, mode):
    need(mode in MODES and len(tape) == 280*28 and tape[150*28-4:150*28] == struct.pack('<f', 1.), 'bad prefix')
    gap = struct.pack('<7f', 0, 0, 0, 0, 0, 0, 1 if mode == 'keep' else -1)*10
    need(any(tape[i:i+24] != bytes(24) for i in range(150*28, 160*28, 28)), 'not a new intervention')
    return tape[:150*28]+gap+tape[160*28:]


def originals():
    doc = ref.ref.read(ref.HERE/'pilot.json.gz')
    need(digest(ref.check(ref.locked(), 'pilot')) == host.PILOT, 'pilot changed')
    g, = [r for r in doc['groups'] if r['index'] == 14]
    need(len(g['units']) == 5 and all(host.load(u['motion']['signals'][149], j//2)
         for j, u in enumerate(g['units'][:4])), 'not a known loaded start')
    return g['units'][:4]


def inputs(store):
    parts, g = [], ref.group(14)
    for j, u in enumerate(originals()):
        m = u['motion']
        key = g['keys'][j]
        path = store/key
        need(read(path/'issued.spent') == key == m['key'] and read(path/'verified.json') == u and
             read(path/'measured.json') == {k:u[k] for k in ('motion', 'wall_ns')} and
             read(path/'replay.spent') == dict(motion=digest(m), commands=m['commands']) and
             sha((path/'input.bddl').read_bytes()) == g['bddl'][j], 'unverified original')
        data = (path/'applied.bin').read_bytes()
        need(sha(data) == m['commands'] and len(data) == 7840 and
             all(-1 <= x <= 1 for x in struct.unpack('<1960f', data)), 'changed private tape')
        parts.append(data)
    return parts


def arm_proof(data):
    return dict(commands=sha(data), blocks=[sha(data[i:i+280]) for i in range(0, len(data), 280)])


def proof(parts):
    return dict(asset=sha(b''.join(parts)), inputs=[sha(x) for x in parts],
                outputs={m:[arm_proof(patch(x, m)) for x in parts] for m in MODES})


def design(cat, motor):
    known = originals()
    need(motor['inputs'] == [u['motion']['commands'] for u in known] and
         len(set(motor['inputs']+[row['commands'] for m in MODES for row in motor['outputs'][m]])) == 12,
         'wrong source or unmodified tape')
    routes = {m:host.freeze(cat, [TARGET], sha(adapter(m)), sha(adapter('skill')), motor['asset'], 10) for m in MODES}
    keys = {j['key'] for plan in routes.values() for j in plan['jobs']}
    need(len(keys) == 8 and not keys & set(ref.group(14)['keys']), 'duplicate trial')
    return dict(trial='known-load-zero-arm-gap-v1', code=source(Path(__file__)), motor=motor, plans=routes,
                pilot=host.PILOT, order=list(MODES))


def files(folder, mode):
    return folder/(mode+'.py'), folder/'skill.py', folder/'motor.bin'


def measure(signals, role):
    obj = role//2
    # A supported release is distinct from losing the object while it is high.
    def high_loss(row):
        return row[4*obj+2] > 10000 and (row[13] >> (2*obj)) & 3 != 3
    lost = next((i+1 for i in range(150, 160) if high_loss(signals[i])), None)
    supported = next((i+1 for i in range(150, 280) if signals[i][14] & (1 << obj)), None)
    return dict(z150_um=signals[149][4*obj+2], loaded150=host.load(signals[149], obj),
                lost_during_gap=lost, loaded160=host.load(signals[159], obj),
                first_support=supported, z160_um=signals[159][4*obj+2])


def verify_route(unit, planned, mode):
    t = unit['trace']
    need(t['commands'] == planned['commands'] and [k['applied'] for k in t['blocks']] == planned['blocks'] and
         [k['writer'] for k in t['blocks']] == ['skill']*15+['direct']*13, 'wrong delivered route')
    x = unit['blocks'][15]
    need(x['grip'] == sha(struct.pack('<f', 1 if mode == 'keep' else -1)*10) and x['axes'] == sha(bytes(240)),
         'wrong gap action')


def compare(a, b, reference, j):
    r, s = a['record']['signals'], b['record']['signals']
    left, right = a['blocks'], b['blocks']
    prefix = (r[:150] == s[:150] == reference[:150] and left[:15] == right[:15] and
              all(x['packet'] == y['packet'] for x, y in zip(a['trace']['blocks'][:16], b['trace']['blocks'][:16], strict=True)))
    need(all(x['axes'] == y['axes'] for x, y in zip(left, right, strict=True)) and
         [k for k, (x, y) in enumerate(zip(left, right)) if x['grip'] != y['grip']] == [15], 'not isolated')
    result = {key:measure(signals, j) for key, signals in zip(MODES, (r, s), strict=True)}
    return dict(role=j, same_prefix=prefix, eligible=prefix and all(v['loaded150'] for v in result.values()), **result)


def report(cat, order, ev):
    need(design(cat, order['motor']) == order and set(ev) == set(MODES), 'bad registration')
    summary = {}
    for m in MODES:
        p = order['plans'][m]
        result = host.verify(cat, p, digest(p), ev[m], digest(ev[m]))
        for j, unit in enumerate(ev[m]['units']):
            verify_route(unit, order['motor']['outputs'][m][j], m)
        summary[m] = dict(card=result['card'], transport=result['transport'], seal=result['seal'])
    rows = [compare(ev['keep']['units'][j], ev['open']['units'][j], u['motion']['signals'], j)
            for j, u in enumerate(originals())]
    matched = [r for r in rows if r['eligible']]
    for m in MODES:
        summary[m].update(lost=sum(r[m]['lost_during_gap'] is not None for r in matched),
                          retained=sum(r[m]['loaded160'] for r in matched))
    return dict(release=digest(order), paired_opportunities=len(matched), groups=1, routes=summary,
                rows=rows, policy_score=None, new_tasks=0)


def guard(store, folder, cat, order):
    pin = digest(order)
    parts = inputs(store)
    need(not (HERE/'report.json').exists() and not (store/('gap-'+pin+'.spent')).exists() and
         b''.join(parts) == (folder/'motor.bin').read_bytes() and proof(parts) == order['motor'], 'closed or changed')
    for m in MODES:
        p = order['plans'][m]
        rt.preflight(cat, p, digest(p), store, *files(folder, m))


def publish(store, folder, cat, order):
    need(read(store/('gap-'+digest(order)+'.spent')) == order, 'missing issue')
    parts = inputs(store)
    need(proof(parts) == order['motor'] and b''.join(parts) == (folder/'motor.bin').read_bytes(), 'motor drift')
    start, = [s for s in cat['starts'] if s['id'] == TARGET]
    batches = {}
    for m in MODES:
        p = order['plans'][m]
        rt.files_ok(p, *files(folder, m))
        root = store/('batch-'+digest(p))
        ev = read(root/'evidence.json')
        need(read(root/'plan.json') == p and read(root/'report.json') == host.verify(cat, p, digest(p), ev, digest(ev)),
             'unmatched batch')
        for j, (job, unit) in enumerate(zip(p['jobs'], ev['units'], strict=True)):
            path = store/job['key']
            raw = {k:v for k,v in unit.items() if k != 'attested'}
            raw['trace'] = {k:v for k,v in unit['trace'].items() if k not in ('replayed','replay_ns')}
            need(read(path/'issued.spent') == job['key'] and read(path/'verified.json') == unit and
                 read(path/'measured.json') == raw and read(path/'first.json') == unit['first'] and
                 read(path/'replay.spent') == rt.replay_token(start, unit) and
                 sha((path/'input.bddl').read_bytes()) == job['bddl'] and
                 (path/'applied.bin').read_bytes() == patch(parts[j], m), 'changed private evidence')
        batches[m] = ev
    card = report(cat, order, batches)
    for m in MODES:
        rt.physical.put(HERE/(m+'.json.gz'), gzip.compress((canonical(batches[m])+'\n').encode('ascii'), mtime=0))
    save(HERE/'report.json', card)
    print('published', digest(card))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--freeze', action='store_true')
    for k in ('preflight', 'issue', 'publish', 'verify'):
        how.add_argument('--'+k, metavar='PIN')
    cli.add_argument('--store', type=Path)
    cli.add_argument('--folder', type=Path)
    a = cli.parse_args()
    cat = host.catalog()
    if a.freeze:
        where = a.folder.resolve()
        store = a.store.resolve(strict=True)
        need(not where.exists() and not where.is_relative_to(ROOT) and not store.is_relative_to(ROOT) and
             not ORDER.exists() and not (store/'STOP').exists(), 'closed or invalid folder')
        parts = inputs(store)
        order = design(cat, proof(parts))
        where.mkdir()
        rt.physical.put(where/'motor.bin', b''.join(parts))
        for m in (*MODES, 'skill'):
            rt.physical.put(where/(m+'.py'), adapter(m))
        save(ORDER, order)
        print('proposed', digest(order))
    else:
        order = read(ORDER)
        need(order == design(cat, order['motor']), 'registration drift')
        if a.verify:
            card = report(cat, order, {m:ref.ref.read(HERE/(m+'.json.gz')) for m in MODES})
            need(digest(card) == a.verify and canonical(card) == canonical(read(HERE/'report.json')), 'changed result')
            print('verified', digest(card), 'paired', card['paired_opportunities'])
        else:
            pin = digest(order)
            need((a.preflight or a.issue or a.publish) == pin, 'wrong pin')
            store = a.store.resolve(strict=True)
            folder = a.folder.resolve(strict=True)
            if a.publish:
                publish(store, folder, cat, order)
            else:
                guard(store, folder, cat, order)
                if a.issue:
                    save(store/('gap-'+pin+'.spent'), order)
                    for m in MODES:
                        p = order['plans'][m]
                        rt.dispatch(cat, p, digest(p), store, *files(folder, m))
                    print('all closed', pin)
