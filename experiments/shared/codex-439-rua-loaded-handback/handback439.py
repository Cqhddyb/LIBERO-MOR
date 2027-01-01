"""Locked three-route engineering calibration. Never obtain a score from a partial group."""
import argparse
import gzip
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT/'scripts')]
import vla_diag_rua_lift as host
import vla_diag_rua_lift_runtime as runtime
from vla_diag_rua_lift import canonical, digest, need, read, save, sha, source, ref, task

ARMS = ('direct', 'hybrid', 'fault')
DEMO, TEST = 9, 5
TARGET = '438-05'
SPLIT = HERE/'motor.json'
ORDER = HERE/'release.json'


def adapter(mode):
    text = (HERE/'controller.py').read_text(encoding='utf8')
    need(mode in (*ARMS, 'skill') and text.count("MODE = 'template'") == 1, 'controller template drift')
    return text.replace("MODE = 'template'", f'MODE = {mode!r}').encode('ascii')


def provenance():
    # Only the already closed pilot is permitted for constructing the motor library.
    p = ref.locked()
    report = ref.check(p, 'pilot')
    need(digest(report) == host.PILOT and DEMO in report['eligible'] and TEST not in p['phases']['pilot'], 'split drift')
    d, t = [p['groups'][i] for i in (DEMO, TEST)]
    need(d['graph'][0] == 'living' and t['graph'][0] == 'kitchen' and d['graph'][1:] == t['graph'][1:] and
         d['seed'] != t['seed'] and not set(d['requests']) & set(t['requests']), 'not a different surface')
    for j in range(4):
        a, b = [task.generate(i, j)[0] for i in (DEMO, TEST)]
        need(a['instruction'] == b['instruction'] and a['zones_mm'] == b['zones_mm'], 'different geometry or text')
    doc = ref.ref.read(ref.HERE/'pilot.json.gz')
    demo, = [r for r in doc['groups'] if r['index'] == DEMO]
    return d, demo['units'][:4]


def describe(data):
    d, units = provenance()
    need(len(data) == 4*280*28, 'motor length')
    motions = []
    for j, u in enumerate(units):
        tape = data[j*7840:(j+1)*7840]
        m = u['motion']
        need(u['replayed'] == digest(m) and sha(tape) == m['commands'] and m['key'] == d['keys'][j] and
             all(-1 <= v <= 1 for v in struct.unpack('<1960f', tape)) and
             all(a[-1] == 1. for a in struct.iter_unpack('<7f', tape[150*28:160*28])), 'bad source or fault not isolated')
        blocks = [tape[k:k+280] for k in range(0, len(tape), 280)]
        motions.append(dict(source=m['key'], commands=m['commands'], blocks=[dict(
            axes=sha(b''.join(b[n:n+24] for n in range(0, 280, 28))),
            grip=sha(b''.join(b[n+24:n+28] for n in range(0, 280, 28))), applied=sha(b)) for b in blocks],
            fault_block=sha(b''.join(blocks[15][n:n+24]+struct.pack('<f', -1.) for n in range(0, 280, 28))),
            fault_commands=sha(mutate(tape))))
    return dict(development=DEMO, test=TEST, asset=sha(data), pilot=host.PILOT, motions=motions,
                adapters={m:sha(adapter(m)) for m in (*ARMS, 'skill')})


def mutate(tape):
    out = bytearray(tape)
    for i in range(150, 160):
        struct.pack_into('<f', out, 28*i+24, -1.)
    return bytes(out)


def prepare(store, folder):
    need(not folder.is_relative_to(ROOT) and not store.is_relative_to(ROOT) and not folder.exists() and
         not SPLIT.exists() and not (store/'STOP').exists(), 'closed or invalid storage')
    d, units = provenance()
    parts = []
    for j, u in enumerate(units):
        key = d['keys'][j]
        src = store/key
        m = u['motion']
        need(read(src/'issued.spent') == key and read(src/'verified.json') == u and
             read(src/'measured.json') == {k:u[k] for k in ('motion', 'wall_ns')} and
             read(src/'replay.spent') == dict(motion=digest(m), commands=m['commands']) and
             sha((src/'input.bddl').read_bytes()) == d['bddl'][j], 'mismatched demonstration')
        parts.append((src/'applied.bin').read_bytes())
    data = b''.join(parts)
    card = describe(data)
    folder.mkdir()
    runtime.physical.put(folder/'motor.bin', data)
    for mode in (*ARMS, 'skill'):
        runtime.physical.put(folder/(mode+'.py'), adapter(mode))
    save(SPLIT, card)
    print('development only', digest(card), card['asset'])


def audit_asset(folder):
    card = read(SPLIT)
    need(not folder.is_relative_to(ROOT) and describe((folder/'motor.bin').read_bytes()) == card and
         all(adapter(m) == (folder/(m+'.py')).read_bytes() for m in (*ARMS, 'skill')), 'changed controller')
    return card


def design(cat):
    card = read(SPLIT)
    d, units = provenance()
    need(card['development'] == 9 and card['test'] == 5 and card['pilot'] == host.PILOT and
         card['adapters'] == {m:sha(adapter(m)) for m in (*ARMS, 'skill')} and
         [m['source'] for m in card['motions']] == d['keys'][:4] and
         [m['commands'] for m in card['motions']] == [u['motion']['commands'] for u in units], 'bad source')
    plans = {}
    for mode in ARMS:
        model = card['adapters']
        plans[mode] = host.freeze(cat, [TARGET], model[mode], None if mode == 'direct' else model['skill'],
                                  card['asset'], 10)
    keys = [j['key'] for p in plans.values() for j in p['jobs']]
    need(len(set(keys)) == len(keys) == 12 and not set(keys) & set(d['keys']), 'repeated key')
    return dict(arms=list(ARMS), motor=digest(card), code=source(Path(__file__)), plans=plans)


def check_route(unit, mode, j, card):
    motion = card['motions'][j]
    trace = unit['trace']
    need(trace['commands'] == motion['fault_commands' if mode == 'fault' else 'commands'], 'wrong tape')
    for k, (b, extra, src) in enumerate(zip(trace['blocks'], unit['blocks'], motion['blocks'], strict=True)):
        fault = mode == 'fault' and k == 15
        need(b['at'] == k*10 and b['writer'] == ('skill' if k < 15 and mode != 'direct' else 'direct') and
             extra['axes'] == src['axes'] and extra['grip'] == (sha(struct.pack('<10f', *([-1.]*10))) if fault else src['grip']) and
             b['selected'] == b['applied'] == extra['applied'] == (motion['fault_block'] if fault else src['applied']),
             'wrong policy, writer, channel or intervention')


def contrast(d, h, f):
    dt, ht, ft = [u['trace'] for u in (d, h, f)]
    ds, hs, fs = [u['record']['signals'] for u in (d, h, f)]
    dp, hp, fp = [[b['packet'] for b in t['blocks']] for t in (dt, ht, ft)]
    check = dict(packets=dp == hp, blocks=d['blocks'] == h['blocks'], signals=ds == hs,
                 actions=dt['commands'] == ht['commands'], states=dt['states'] == ht['states'],
                 raw_contacts=dt['raw'] == ht['raw'])
    before = h['blocks'][:15] == f['blocks'][:15] and hp[:16] == fp[:16] and hs[:150] == fs[:150]
    different = [k for k, (a, b) in enumerate(zip(h['blocks'], f['blocks'], strict=True)) if a['grip'] != b['grip']]
    axes = all(a['axes'] == b['axes'] for a, b in zip(h['blocks'], f['blocks'], strict=True))
    need(axes and different == [15], 'not a gripper-only fault')
    return dict(parity=check, direct_hybrid_identical=all(check.values()), fault_prefix=before,
                fault_grip_only=True, first_different_signal=next((k for k, (a, b) in
                enumerate(zip(hs, fs, strict=True), 1) if a != b), None))


def score(cat, order, evidence):
    need(set(evidence) == set(ARMS) and order == design(cat), 'incomplete calibration')
    results = {}
    card = read(SPLIT)
    for mode in ARMS:
        plan = order['plans'][mode]
        batch = evidence[mode]
        result = host.verify(cat, plan, digest(plan), batch, digest(batch))
        for j, u in enumerate(batch['units']):
            check_route(u, mode, j, card)
        results[mode] = result
    rows = []
    for j in range(4):
        comparison = contrast(*(evidence[m]['units'][j] for m in ARMS))
        details = {}
        for mode in ARMS:
            r = results[mode]['rows'][j]
            g = r['grade']
            take = [x for x in r['handbacks'] if x['next'] == 'direct']
            need([x['end'] for x in take] == ([] if mode == 'direct' else [150]), 'unexpected takeover')
            signals = evidence[mode]['units'][j]['record']['signals']
            lost = next((t for t in range(151, 281) if not host.load(signals[t-1], j//2)), None)
            details[mode] = dict(strict=g['strict'], tolerant=g['tolerant'], nominal=g['nominal20'],
                                 loaded_at_150=host.load(signals[149], j//2), first_not_loaded_after=lost,
                                 first_high_loss=g['first_high_loss'], hold=g['first_hold'], low=g['first_lowered'],
                                 clear20=g['final20'], peak_um=g['peak_um'], grasp_runs=len(g['grips']))
        rows.append(dict(role=j, comparison=comparison, details=details))
    return dict(release=digest(order), seals={m:digest(evidence[m]) for m in ARMS},
                cards={m:results[m]['card'] for m in ARMS}, transport={m:results[m]['transport'] for m in ARMS},
                rows=rows, policy_family='fixed demonstration controller', model_score=None)


def args_for(folder, mode):
    return folder/(mode+'.py'), None if mode == 'direct' else folder/'skill.py', folder/'motor.bin'


def terminal(store, pin):
    return store/('handback-'+pin+'.spent')


def execute(store, folder, cat, order, pin, issue):
    need(not terminal(store, pin).exists() and not (HERE/'report.json').exists(), 'closed')
    audit_asset(folder)
    for mode in ARMS:
        p = order['plans'][mode]
        runtime.preflight(cat, p, digest(p), store, *args_for(folder, mode))
    if issue:
        save(terminal(store, pin), order)
        for mode in ARMS:
            need(design(cat) == order, 'code drift')
            p = order['plans'][mode]
            print('begin', mode, flush=True)
            runtime.dispatch(cat, p, digest(p), store, *args_for(folder, mode))
        print('all closed', pin)


def publish(store, folder, cat, order, pin):
    need(read(terminal(store, pin)) == order, 'unissued experiment')
    audit_asset(folder)
    starts = {s['id']:s for s in cat['starts']}
    data = (folder/'motor.bin').read_bytes()
    evidence = {}
    for mode in ARMS:
        p = order['plans'][mode]
        batch = store/('batch-'+digest(p))
        ev = read(batch/'evidence.json')
        need(read(batch/'plan.json') == p and host.verify(cat, p, digest(p), ev, digest(ev)) == read(batch/'report.json'),
             'wrong private batch')
        for j, (job, u) in enumerate(zip(p['jobs'], ev['units'], strict=True)):
            base = store/job['key']
            tape = data[j*7840:(j+1)*7840]
            measured = {k:v for k,v in u.items() if k != 'attested'}
            measured['trace'] = {k:v for k,v in u['trace'].items() if k not in ('replayed','replay_ns')}
            need(read(base/'issued.spent') == job['key'] and read(base/'measured.json') == measured and
                 read(base/'verified.json') == u and read(base/'first.json') == u['first'] and
                 read(base/'replay.spent') == runtime.replay_token(starts[TARGET], u) and
                 sha((base/'input.bddl').read_bytes()) == job['bddl'] and
                 (base/'applied.bin').read_bytes() == (mutate(tape) if mode == 'fault' else tape), 'changed original')
        evidence[mode] = ev
    report = score(cat, order, evidence)
    for mode in ARMS:
        raw = (canonical(evidence[mode])+'\n').encode('ascii')
        runtime.physical.put(HERE/(mode+'.json.gz'), gzip.compress(raw, mtime=0))
    save(HERE/'report.json', report)
    print('published', digest(report))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--prepare', action='store_true')
    mode.add_argument('--freeze', action='store_true')
    for name in ('preflight', 'issue', 'publish', 'verify'):
        mode.add_argument('--'+name, metavar='PIN')
    cli.add_argument('--store', type=Path)
    cli.add_argument('--motor', type=Path)
    args = cli.parse_args()
    if args.prepare:
        prepare(args.store.resolve(strict=True), args.motor.resolve())
    else:
        cat = host.catalog()
        order = design(cat)
        pin = digest(order)
        if args.freeze:
            audit_asset(args.motor.resolve(strict=True))
            save(ORDER, order)
            print('proposed', pin)
        need(order == read(ORDER), 'different study design')
        if args.verify:
            report = score(cat, order, {m:ref.ref.read(HERE/(m+'.json.gz')) for m in ARMS})
            need(digest(report) == args.verify and canonical(report) == canonical(read(HERE/'report.json')), 'wrong report')
            print('verified', digest(report), '12 complete one-shot trials')
        elif not args.freeze:
            need((args.preflight or args.issue or args.publish) == pin, 'wrong authorization')
            params = args.store.resolve(strict=True), args.motor.resolve(strict=True), cat, order, pin
            if args.publish:
                publish(*params)
            else:
                execute(*params, bool(args.issue))
