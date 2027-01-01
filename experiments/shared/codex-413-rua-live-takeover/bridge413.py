"""Trusted live rendezvous. The external model only receives a framed prompt and raw RGBs."""
from hashlib import sha256
from pathlib import Path
import subprocess
import time

from live413 import (HERE, FILES, ORDER, SKILLS, MODEL, branch, canonical, digest, h, need, peer, read, save,
                     sha, source, unpack, permit, check_branch, originals, assess)


def put(path,data):
    with path.open('xb') as dst:
        dst.write(data)


def actor_check(actor,spec):
    need({f.name for f in actor.iterdir()}=={*FILES,'spool','motor.bin','visual.bin'} and
         all(source(actor/name)==v for name,v in spec['config']['code'].items()) and
         branch.motors(actor)==read(branch.HERE/'design.json')['config']['heads'], 'wrong motor or agent')


def stage(actor,spec,weights):
    actor.mkdir()
    (actor/'spool').mkdir()
    for name,path in FILES.items():
        put(actor/name,path.read_bytes())
    for name in ('motor.bin','visual.bin'):
        put(actor/name,(weights/name).read_bytes())
    actor_check(actor,spec)


def response(q,turn,blob):
    return sha256(blob).digest() + (b'R' if turn['value']==q['stalled'] else b'K')


def exchange_once(box,issued,k,q,model,fixture,allow):
    need(box.name==k['decision'] and {p.name for p in box.iterdir()}=={'input','ready'}, 'stale rendezvous')
    blob = (box/'input').read_bytes()
    packet,frames = unpack(blob,q)
    need(sha(packet)==k['packet'] and q['header']==k['header'] and q['stalled']==k['stalled'],'not preregistered')
    unit = issued/k['key']
    allow()
    unit.mkdir()
    save(unit/'issued.spent',k)
    begin = time.perf_counter_ns()
    reply = model(packet)
    elapsed = time.perf_counter_ns()-begin
    save(unit/'private.json',dict(reply=reply,wait_ns=elapsed))
    turn = peer.src.project(reply,q['text'],frames,'feedback',elapsed,fixture)
    save(unit/'turn.json',turn)
    put(box/'reply',response(q,turn,blob))
    (box/'sent').touch(exist_ok=False)
    return turn


def inspect_exchange(box,issued,k,q,fixture):
    unit = issued/k['key']
    need(box.name==k['decision'] and {p.name for p in box.iterdir()}=={'input','ready','reply','sent','received'}
         and read(unit/'issued.spent')==k, 'incomplete feedback')
    blob = (box/'input').read_bytes()
    packet,frames = unpack(blob,q)
    ans = read(unit/'private.json')
    turn = peer.src.project(ans['reply'],q['text'],frames,'feedback',ans['wait_ns'],fixture)
    need(sha(packet)==k['packet'] and read(unit/'turn.json')==turn and
         (box/'reply').read_bytes()==response(q,turn,blob), 'mismatched receipt')
    return turn


def audit_arm(data,phase,cond,root,store):
    cat,spec,_,questions = data
    actor = root/'actor'
    actor_check(actor,spec)
    fixture = read(MODEL/'gate.json')
    group = spec['batches'][phase][cond]
    plan = group['plan']
    folder = store/('batch-'+digest(plan))
    ev = read(folder/'evidence.json')
    expected = h.verify(cat,plan,digest(plan),ev,digest(ev))
    need(read(folder/'plan.json')==plan==read(root/(cond+'.json')) and
         read(folder/'receipts.json')==ev['ledger'] and read(folder/'result.json')==expected, 'bad physical evidence')
    prior = originals(phase)
    turns = []
    for i,(k,r,t) in enumerate(zip(group['calls'],ev['ledger']['records'],ev['traces'],strict=True)):
        turn = inspect_exchange(actor/'spool'/k['decision'],root/'issued',k,questions[k['control']],fixture)
        unit = store/k['control']
        tape = (unit/'applied.bin').read_bytes()
        need(read(unit/'issued.spent')==r['binding']['key']==k['control'] and read(unit/'trace.json')==t and
             read(unit/'replay.spent')==dict(commands=t['commands'],motion=t['replayed']) and
             read(unit/'measured.json')==dict(record=r,trace={n:v for n,v in t.items() if n not in ('replayed','replay_ns')}) and
             sha((unit/'input.bddl').read_bytes())==r['binding']['bddl'] and sha(tape)==t['commands'] and
             branch.block_hashes(tape)==[b['applied'] for b in t['blocks']], 'no exact physical evidence')
        retry = turn['value']==k['stalled']
        check_branch(r['binding'],r,t,prior[cond+('_retry' if retry else '_keep')],i,retry)
        turns.append(turn)
    return dict(turns=turns,evidence=ev)


def collect(data,phase,root,store):
    groups = data[1]['batches'][phase]
    calls = [k for b in groups.values() for k in b['calls']]
    need({p.name for p in (root/'issued').iterdir()}=={k['key'] for k in calls} and
         {p.name for p in (root/'actor'/'spool').iterdir()}=={k['decision'] for k in calls}, 'unexpected call or missing key')
    doc = {c:audit_arm(data,phase,c,root,store) for c in ORDER[phase]}
    return doc,assess(data,phase,doc)


def fresh(data,phase,store):
    need(store.is_dir() and not (store/'STOP').exists(),'stopped')
    for bundle in data[1]['batches'][phase].values():
        plan = bundle['plan']
        need(not (store/('batch-'+digest(plan))).exists() and
             all(not (store/j['key']).exists() for j in plan['registration']['jobs']), 'prior reservation')


def command(python,archive,plan,cond,root,store):
    return [str(python),'-B','-I','-u',str(Path(h.__file__).resolve()),str(archive),'run',
            '--upper',str(root/'actor'/'upper.py'),'--skill',str(root/'actor'/SKILLS[cond]),
            '--plan',str(root/(cond+'.json')),'--pin',digest(plan),'--store',str(store)]


def run(data,phase,root,store,weights,python,archive,issuer,allow,model):
    """A blocking step-160 call; never open a previous episode as the source of the query."""
    _,spec,_,questions = data
    fresh(data,phase,store)
    actor,issued = root/'actor',root/'issued'
    stage(actor,spec,weights)
    issued.mkdir()
    spool = actor/'spool'
    fixture = read(MODEL/'gate.json')
    def guard():
        need(not any((p/'STOP').exists() for p in (spool,root,store)) and
             read(HERE/(phase+'.release.json'))==permit(spec,phase,issuer) and
             digest(read(HERE/'plan.json'))==digest(spec) and
             source(Path(__file__))==spec['config']['bridge'] and source(HERE/'live413.py')==spec['config']['reader'],
             'manual stop or changed sources')
    total = 0
    for cond in ORDER[phase]:
        guard()
        actor_check(actor,spec)
        b = spec['batches'][phase][cond]
        plan = b['plan']
        save(root/(cond+'.json'),plan)
        allow()
        with (root/(cond+'.log')).open('xb') as log:
            proc = subprocess.Popen(command(python,archive,plan,cond,root,store),stdin=subprocess.DEVNULL,
                                    stdout=log,stderr=subprocess.STDOUT)
            try:
                for k in b['calls']:
                    box = spool/k['decision']
                    deadline = time.monotonic()+150
                    while not (box/'ready').exists():
                        need(proc.poll() is None and time.monotonic()<deadline,'simulation stopped before decision')
                        time.sleep(.025)
                    guard()
                    exchange_once(box,issued,k,questions[k['control']],model,fixture,allow)
                    total += 1
                    print('delivered',total,flush=True)
                need(proc.wait(timeout=170)==0,'incomplete simulation or replay')
            finally:
                if proc.poll() is None:
                    # Never kill a simulator mid-step: the agent sees STOP and fails closed at the handoff.
                    (spool/'STOP').touch()
                    proc.wait(timeout=180)
        raw = (root/(cond+'.log')).read_bytes().lower()
        need(not any(bad in raw for bad in (b'qacc',b'warning:',b'nan detected',b'error:',b'traceback')),
             'physical warning')
        audit_arm(data,phase,cond,root,store)
    guard()
    return collect(data,phase,root,store)
