"""Frozen calibration: C, Q and E. Offline verification never reads the private action store."""
import argparse
import gzip
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = HERE.parent/'codex-441-rua-grip-fallback'
sys.path[:0] = [str(ROOT/'scripts'),str(OLD)]
import fallback441 as old
import vla_diag_rua_mixed_lift as host
import vla_diag_rua_mixed_runtime as runtime
from vla_diag_rua_mixed_lift import lift, canonical, digest, need, read, save, sha, source

ORDER = HERE/'release.json'
PRIOR = '4d74a4cdd57b67a6965183ae9ef7f12b176c21ecf8367436716e892312a1b75e'
MODES = ('C','Q','E')
ROUTE = ['skill']*12+['direct']*2+['skill']*10


def adapter(name):
    text = (HERE/'fixture.py').read_text('utf8')
    need(name in ('direct','skill') and text.count("WRITER = 'template'") == 1, 'template drift')
    return text.replace("WRITER = 'template'",f'WRITER = {name!r}').encode('ascii')


def f32(x):
    return struct.unpack('<f',struct.pack('<f',x))[0]


def encode(tape, mode):
    need(mode in MODES and len(tape) == 7840, 'wrong control')
    raw = list(struct.iter_unpack('<7f',tape))
    out, residual, accumulated = bytearray(), [0.]*6, [0.]*6
    changed = 0
    peak = 0.
    for i, row in enumerate(raw):
        axes = []
        for j in range(6):
            c = f32((row[j]+raw[i^1][j])/2)
            x = c
            if mode != 'C':
                target = 127*c+residual[j]
                integer = max(-127,min(127,round(target)))
                x = f32(integer/127)
                if mode == 'E':
                    residual[j] = target-integer
            changed += int(x != c)
            accumulated[j] += x-c
            peak = max(peak,abs(accumulated[j]))
            axes.append(x)
        out.extend(struct.pack('<7f',*axes,row[6]))
    # Full final proposal is validated but these four rows must never be delivered.
    out.extend(struct.pack('<7f',0,0,0,0,0,0,raw[-1][6])*4)
    return bytes(out), dict(changed_axes=changed,peak_abs_prefix_error=peak)


def expected(tape, mode):
    native, metrics = encode(tape,mode)
    blocks, t = [], 0
    for writer in ROUTE:
        h = 12 if writer=='skill' else 10
        n = min(h,280-t)
        full = native[t*28:(t+h)*28]
        need(len(full)==28*h, 'missing motor rows')
        blocks.append(dict(at=t,writer=writer,used=n,proposal=sha(full),**host.segment(full[:n*28])))
        t += n
    need(t==280 and blocks[-1]['used']==8 and native[24:7840:28]==tape[24::28] and
         host.segment(native[:7840])['grip']==host.segment(tape)['grip'], 'tail or gripper drift')
    return native, dict(commands=sha(native[:7840]),bound=digest(blocks),grip=host.segment(tape)['grip'],**metrics)


def compile_controls(parts):
    media, manifests = {}, {}
    for mode in MODES:
        pairs = [expected(x,mode) for x in parts]
        media[mode] = b''.join(x[0] for x in pairs)
        manifests[mode] = dict(asset=sha(media[mode]), commands=[x[1] for x in pairs])
    return media, manifests


def design(cat, controls):
    prior = read(old.ORDER)
    need(digest(prior)==PRIOR and prior['motor']['inputs']==[u['motion']['commands'] for u in old.originals()],
         'unexpected source')
    taken = set(prior['motor']['inputs']) | {b['commands'] for r in prior['motor']['outputs'].values() for b in r}
    plans = {m:host.freeze(cat,[old.TARGET],sha(adapter('direct')),sha(adapter('skill')),controls[m]['asset'],10,12)
             for m in MODES}
    new = [r['commands'] for m in MODES for r in controls[m]['commands']]
    keys = {j['key'] for p in plans.values() for j in p['jobs']}
    old_keys = set(lift.ref.group(14)['keys']) | {j['key'] for p in prior['plans'].values() for j in p['jobs']}
    need(len(set(new))==len(new)==len(keys)==12 and not taken.intersection(new) and not keys & old_keys,
         'old or repeated trial')
    for j in range(4):
        need(len({controls[m]['commands'][j]['grip'] for m in MODES})==1,'different gripper')
    return dict(study='paired-osc-fixed-point-v1', prior=PRIOR, modes=list(MODES), controls=controls, plans=plans,
                code=[source(f) for f in (Path(__file__),Path(old.__file__),HERE/'fixture.py')])


def files(root, mode):
    return tuple(root/mode/name for name in ('direct.py','skill.py','motor.bin'))


def freeze(store, folder, cat):
    need(not ORDER.exists() and not folder.exists() and not (store/'STOP').exists(), 'already prepared or stopped')
    media, controls = compile_controls(old.inputs(store))
    order = design(cat,controls)
    folder.mkdir()
    for m in MODES:
        (folder/m).mkdir()
        for path, data in zip(files(folder,m),[adapter('direct'),adapter('skill'),media[m]],strict=True):
            runtime.physical.put(path,data)
    save(ORDER,order)
    print('frozen',digest(order),flush=True)


def report(cat, order, mode, ev):
    p = order['plans'][mode]
    r = host.verify(cat,p,digest(p),ev,digest(ev))
    expected = order['controls'][mode]['commands']
    for u, x in zip(ev['units'],expected,strict=True):
        tr = u['trace']
        need([b['writer'] for b in tr['blocks']]==ROUTE and tr['commands']==x['commands'] and
             digest([host.bound(b) for b in tr['blocks']])==x['bound'], 'not planned commands')
    t = r['transport']
    need([t[k] for k in ('direct_ticks','skill_ticks','returned','redelegated','terminal','discarded','captures','hits')]
         == [80,1040,88,80,4,16,192,176] and r['card']['next_direct']==4, 'wrong routing')
    return r


def public(cat, order, mode):
    ev = lift.ref.ref.read(HERE/(mode+'.json.gz'))
    r = report(cat,order,mode,ev)
    need(read(HERE/(mode+'.seal.json')) == dict(release=digest(order),evidence=digest(ev),report=digest(r)),
         'wrong public seal')
    return ev,r


def private(cat, order, store, folder, mode):
    p = order['plans'][mode]
    root = store/('batch-'+digest(p))
    ev = read(root/'evidence.json')
    card = report(cat,order,mode,ev)
    need(read(root/'plan.json')==p and canonical(read(root/'report.json'))==canonical(card),'private batch mismatch')
    s, = [s for s in cat['starts'] if s['id']==old.TARGET]
    media = files(folder,mode)[2].read_bytes()
    for j,(job,u) in enumerate(zip(p['jobs'],ev['units'],strict=True)):
        path = store/job['key']
        raw = {k:v for k,v in u.items() if k!='attested'}
        raw['trace'] = {k:v for k,v in u['trace'].items() if k not in ('replayed','replay_ns')}
        native = media[7952*j:7952*(j+1)]
        need(read(path/'issued.spent')==job['key'] and read(path/'measured.json')==raw and
             read(path/'first.json')==u['first'] and read(path/'replay.spent')==runtime.token(s,u) and
             read(path/'verified.json')==u and sha((path/'input.bddl').read_bytes())==job['bddl'] and
             (path/'native.bin').read_bytes()==native and (path/'applied.bin').read_bytes()==native[:7840],
             'physical receipt mismatch')
    return ev,card


def compare(cat, order):
    evidence = {m:public(cat,order,m) for m in MODES}
    rows = []
    for j in range(4):
        units = [pair[0]['units'][j] for pair in evidence.values()]
        need(len({u['trace']['blocks'][0]['packet'] for u in units})==1 and
             len({tuple(b['grip'] for b in u['trace']['blocks']) for u in units})==1,'unmatched packet or gripper')
        item = dict(role=j)
        for m,(_,r) in evidence.items():
            x = r['rows'][j]
            g = x['grade']
            item[m] = dict(strict=g['strict'],tolerant=g['tolerant'],nominal=g['nominal20'],grasped=bool(g['grips']),
                           held=g['first_hold'] is not None,lowered=g['first_lowered'] is not None,
                           high_loss=g['high_loss_ticks']>0,loaded=len(x['events']),
                           **{k:order['controls'][m]['commands'][j][k] for k in ('changed_axes','peak_abs_prefix_error')})
        rows.append(item)
    return dict(release=digest(order),starts=1,requests=4,physical=12,policy_score=None,new_tasks=0,rows=rows,
                arms={m:{k:r[k] for k in ('seal','pin','card','transport','window')} for m,(_,r) in evidence.items()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('op',choices=('freeze','preflight','issue','publish','verify','compare'))
    cli.add_argument('--mode',choices=MODES)
    cli.add_argument('--pin')
    cli.add_argument('--expect')
    cli.add_argument('--store',type=Path)
    cli.add_argument('--folder',type=Path)
    a = cli.parse_args()
    cat = lift.catalog()
    if a.op != 'freeze':
        order = read(ORDER)
        need(digest(order)==a.pin and canonical(order)==canonical(design(cat,order['controls'])), 'release drift')
    if a.op == 'compare':
        card = compare(cat,order)
        if a.expect:
            need(digest(card)==a.expect and canonical(card)==canonical(read(HERE/'report.json')), 'bad summary')
        else:
            save(HERE/'report.json',card)
        print('compared',digest(card))
        return
    m = a.mode
    if a.op == 'verify':
        ev,card = public(cat,order,m)
        need(digest(card)==a.expect,'wrong external report pin')
        print('verified',m,digest(card))
        return
    store,folder = a.store.resolve(strict=True),a.folder.resolve()
    need(not any(path.is_relative_to(ROOT) for path in (store,folder)), 'private files only')
    if a.op == 'freeze':
        return freeze(store,folder,cat)
    media,controls = compile_controls(old.inputs(store))
    need(m in MODES and canonical(order['controls'])==canonical(controls) and
         files(folder,m)[2].read_bytes()==media[m], 'asset drift')
    paths = files(folder,m)
    plan = order['plans'][m]
    runtime.base.files_ok(plan,*paths)
    marker = store/('mixed-'+digest(plan)+'.spent')
    if a.op == 'publish':
        need(read(marker)==order,'not issued')
        ev,card = private(cat,order,store,folder,m)
        runtime.physical.put(HERE/(m+'.json.gz'),gzip.compress((canonical(ev)+'\n').encode('ascii'),mtime=0))
        save(HERE/(m+'.seal.json'),dict(release=digest(order),evidence=digest(ev),report=digest(card)))
        print('verified and exported',m,digest(card))
        return
    need(not marker.exists() and not (HERE/(m+'.json.gz')).exists(), 'closed')
    runtime.preflight(cat,plan,digest(plan),store,*paths)
    if a.op == 'issue':
        for prior in MODES[:MODES.index(m)]:
            public(cat,order,prior)
        save(marker,order)
        runtime.dispatch(cat,plan,digest(plan),store,*paths)


if __name__=='__main__':
    main()
