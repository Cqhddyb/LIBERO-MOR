"""Organizer-only rendezvous. Neither the 8B model nor the agent gets a judge or object pose."""
from hashlib import sha256
import subprocess
import time

import release443 as a
from release443 import host, peer, need, sha, digest, read, save, HERE, MODES, SIZE
import vla_diag_rua_lift_runtime as rt
from control438 import put, resources


def unpack(blob, i, j):
    instruction = a.texts(i)[j].encode('utf8')
    prefix = len(instruction).to_bytes(4, 'little')+instruction
    n = len(prefix)+2*SIZE+36
    first, now = blob[:n], blob[n:]
    need(len(blob) == n*2 and first.startswith(prefix) and now.startswith(prefix), 'bad live input')
    frames = [x[len(prefix):len(prefix)+SIZE] for x in (first,now)]+[now[-SIZE-36:-36]]
    query = a.prompt(i,j)
    raw = peer.wire.packet(query,frames)
    images = list(map(sha,frames))
    key = a.query_key(dict(packet=sha(raw),header=sha(peer.wire.header(query,images))))
    return key, raw, frames, dict(images=images, observations=[sha(first),sha(now)])


def response(blob, answer, i, j):
    need(type(answer) is bool, 'not a valid answer')
    return sha256(blob).digest()+(b'H' if answer == a.ask_high(i,j) else b'L')


def validate(box, issued, i, j, fixture):
    need({f.name for f in box.iterdir()} == {'input','ready','reply','sent','received'}, 'incomplete handoff')
    blob = (box/'input').read_bytes()
    key, _, frames, call = unpack(blob,i,j)
    path = issued/key['key']
    raw = read(path/'private.json')
    turn = peer.src.project(raw['reply'],a.prompt(i,j),frames,'feedback',raw['wait_ns'],fixture)
    need(read(path/'issued.spent') == key == a.query_key(turn) and read(path/'receipt.json') == turn and
         (box/'reply').read_bytes() == response(blob,turn['value'],i,j), 'unmatched live receipt')
    return dict(call,turn=turn)


def serve(box, live, issued, seen, i, j, fixture, allow, model):
    need({f.name for f in box.iterdir()} == {'input','ready'}, 'stale handoff')
    blob = (box/'input').read_bytes()
    key, raw, frames, _ = unpack(blob,i,j)
    if live is None:
        a.register(seen, key)
        allow()
        folder = issued/key['key']
        folder.mkdir()
        save(folder/'issued.spent',key)
        start = time.perf_counter_ns()
        reply = model(raw)
        elapsed = time.perf_counter_ns()-start
        save(folder/'private.json',dict(reply=reply,wait_ns=elapsed))
        turn = peer.src.project(reply,a.prompt(i,j),frames,'feedback',elapsed,fixture)
        need(a.query_key(turn) == key, 'reply drift')
        save(folder/'receipt.json',turn)
    else:
        # Counterfactual actuation ONLY. Require byte-for-byte identity before using the old label.
        need(blob == (live/'input').read_bytes(), 'not the same live observations')
        turn = validate(live,issued,i,j,fixture)['turn']
    put(box/'reply',response(blob,turn['value'],i,j))
    (box/'sent').touch(exist_ok=False)


def fresh(data, phase, store):
    resources(store)
    need(store.resolve().is_dir() and not store.resolve().is_relative_to(a.ROOT), 'private ledger required')
    for label,_,_ in a.batches(phase):
        for p in data[1]['batches'][label]['plans'].values():
            host.check_plan(data[0], p, digest(p))
            keys = ['batch-'+digest(p)] + [j['key'] for j in p['jobs']]
            need(all(not ((store/k).exists() or (store/k).is_symlink()) for k in keys), 'not fresh')


def stage(path, i, end, mode, plan, parts):
    path.mkdir(parents=True)
    (path/'spool').mkdir()
    put(path/'motor.bin',b''.join(parts))
    for name,m in [('upper',mode),('skill','skill')]:
        put(path/(name+'.py'),a.adapter(i,end,m))
    save(path/'plan.json',plan)
    rt.files_ok(plan, path/'upper.py', path/'skill.py', path/'motor.bin')


def command(python, path, store, plan):
    return [str(python),'-B','-I','-u',str(host.SCRIPTS/'vla_diag_rua_lift.py'),'run','--plan',str(path/'plan.json'),
            '--pin',digest(plan),'--store',str(store),'--upper',str(path/'upper.py'),'--skill',str(path/'skill.py'),
            '--asset',str(path/'motor.bin')]


def collect_batch(data, label, i, end, root, store):
    cat,spec,originals = data
    batch = spec['batches'][label]
    parts = a.tapes(store,i,originals[i])
    start, = [s for s in cat['starts'] if s['index'] == i]
    fixture = read(a.MODEL/'gate.json')
    doc = dict(calls=[])
    for m in MODES:
        path = root/label/m
        plan = batch['plans'][m]
        rt.files_ok(plan, path/'upper.py', path/'skill.py', path/'motor.bin')
        folder = store/('batch-'+digest(plan))
        ev = read(folder/'evidence.json')
        need(read(folder/'plan.json') == plan == read(path/'plan.json') and
             read(folder/'report.json') == host.verify(cat,plan,digest(plan),ev,digest(ev)) and
             {b.name for b in (path/'spool').iterdir()} == set('0123'), 'wrong host batch')
        for j,(job,u) in enumerate(zip(plan['jobs'],ev['units'],strict=True)):
            box = path/'spool'/str(j)
            call = validate(box,root/'issued',i,j,fixture)
            if m == 'live':
                doc['calls'].append(call)
            else:
                need(call == doc['calls'][j], 'not the same decision')
            hold = (call['turn']['value'] == a.ask_high(i,j)) == (m == 'live')
            d = store/job['key']
            raw = {k:v for k,v in u.items() if k != 'attested'}
            raw['trace'] = {k:v for k,v in u['trace'].items() if k not in ('replayed','replay_ns')}
            need(read(d/'issued.spent') == job['key'] and read(d/'verified.json') == u and
                 read(d/'measured.json') == raw and read(d/'first.json') == u['first'] and
                 read(d/'replay.spent') == rt.replay_token(start,u) and sha((d/'input.bddl').read_bytes()) == job['bddl']
                 and (d/'applied.bin').read_bytes() == a.override(parts[j],end,hold), 'private execution drift')
        doc[m] = ev
    return doc


def collect(data, phase, root, store):
    doc = {label:collect_batch(data,label,i,end,root,store) for label,i,end in a.batches(phase)}
    expected = {a.query_key(c['turn'])['key'] for b in doc.values() for c in b['calls']}
    need({f.name for f in (root/'issued').iterdir()} == expected, 'missing or extra decisions')
    return doc, a.assess(data,phase,doc)


def run(data, phase, root, store, python, issuer, allow, model):
    cat,spec,originals = data
    release = a.permit(spec,phase,issuer)
    def guard():
        resources(store)
        need(not (root/'STOP').exists() and read(HERE/(phase+'.release.json')) == release and
             digest(read(HERE/'plan.json')) == release['spec'] and
             a.source(HERE/'bridge443.py') == spec['sources']['bridge443.py'] and
             a.source(HERE/'release443.py') == spec['sources']['release443.py'], 'stop or file drift')
    seen = a.used(phase)
    issued = root/'issued'
    issued.mkdir()
    fixture = read(a.MODEL/'gate.json')
    for label,i,end in a.batches(phase):
        parts = a.tapes(store,i,originals[i])
        for m in MODES:
            path = root/label/m
            p = spec['batches'][label]['plans'][m]
            stage(path,i,end,m,p,parts)
            spool = path/'spool'
            guard()
            allow()
            print('start',label,m,flush=True)
            with (path/'process.log').open('xb') as log:
                proc = subprocess.Popen(command(python,path,store,p),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
                try:
                    for j in range(4):
                        box = spool/str(j)
                        deadline = time.monotonic()+150
                        while not (box/'ready').exists():
                            need(proc.poll() is None and time.monotonic()<deadline, 'simulation stopped before handoff')
                            time.sleep(.025)
                        guard()
                        other = None if m == 'live' else root/label/'live'/'spool'/str(j)
                        serve(box,other,issued,seen,i,j,fixture,allow,model)
                    need(proc.wait(timeout=170) == 0, 'incomplete execution or replay')
                finally:
                    if proc.poll() is None:
                        (spool/'STOP').touch()
                        proc.wait(timeout=180)
            log = (path/'process.log').read_bytes().lower()
            need(not any(w in log for w in (b'qacc',b'warning:',b'nan detected',b'error:',b'traceback')), 'host warning')
        doc = collect_batch(data,label,i,end,root,store)
        a.audit_batch(data,label,i,end,doc,a.used(phase))
        print('closed pair',label,flush=True)
    guard()
    return collect(data,phase,root,store)
