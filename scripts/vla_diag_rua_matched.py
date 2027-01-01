"""Four synchronized RUA permissions. Trusted organizer only. No implicit model or robot launch.

Use separate, already authenticated, deterministic *stateless* workers. The host,
not a participant, owns the input encoder, the persistent ledger and all clocks.
No terminal task score is inferred here. See score464.py for replay-backed lifting.
"""
from contextlib import ExitStack
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vla_diag_rua_open_control import CommandWindow, observe, pin, valid, encode, require
from vla_diag_rua_hybrid import Frames, INPUTS
from vla_diag_rua_native_codec import actions

VERSION = 'rua-synchronized-osc-8-v1'
ARMS = ('brain', 'motor', 'fixed', 'adaptive')
ROLES = ('brain', 'motor')
VIEWS = ('agentview', 'robot0_eye_in_hand')
N, H, LIMIT_NS = 280, 8, 120_000_000_000


def sha(blob):
    return sha256(blob).hexdigest()


def register(request, screen, text, brain, motor, *, reports):
    """Request binds the actual task and reset, not a display index or device.

    Brain and motor are commitments to the full model/adapter/preprocessing recipes.
    Asking for DONE changes the required evidence, never the physical or input keys.
    """
    require(all(valid(k) for k in (request, screen, brain, motor)) and brain!=motor and
            type(text) is str and text.strip() and len(text.encode())<=2048 and
            type(reports) is bool, 'invalid registration')
    group = pin(['synchronized-osc', request, brain, motor])
    return dict(version=VERSION, request=request, screen=screen, text=sha(text.encode()),
                brain=brain, motor=motor, reports=reports, group=group,
                trials={a:pin([group,a]) for a in ARMS})


@dataclass(frozen=True)
class Worker:
    """Trusted functions around one isolated worker, NOT submitted Python callbacks.

    prepare(snapshot, mode) -> (original model input key, model-facing bytes).
    exchange(bytes, absolute_cut_ns) -> raw reply bytes (challenge checked by wrapper).
    decode(bytes) -> (delegate, f32[8,7], model_ns or None); motor delegate must be
    None. For mode 'done' return (bool, None, model_ns or None). No arm or ticket
    is passed to the model. Each adapter must bind its model-facing preprocessing.
    """
    identity: str
    prepare: object
    exchange: object
    decode: object


def writer(arm, turn, opening, delegate):
    if arm in ROLES:
        return arm
    if not turn%2:
        return 'motor' if delegate else 'brain'
    if arm=='adaptive' and not delegate:
        return 'brain'
    return opening


class Lane:
    def __init__(self, world, text, now, remaining):
        self.world, self.state = world, world.initial
        self.actual = []
        self.frames = Frames(world.capture, lambda t,c,p,x:x, version=VERSION, permissions={'rgb': VIEWS})
        self.window = CommandWindow(text, self.state, self.advance, budget=N, frames=self.frames,
                                    clock=now, wall_ns=remaining)
        self.opening = None

    def snapshot(self, text, tick):
        require(self.window.tick==len(self.actual)==self.world.tick==tick, 'stale physical owner')
        read = self.window.read if tick<N else self.window.read_final
        # One fresh physical pair per world, shared by both policies, never across ticks.
        fields = {k:self.state[k] for k in INPUTS[2:]}
        for k,view in zip(INPUTS[:2],VIEWS,strict=True):
            fields[k] = read(view, frame=tick, profile='rgb')
        packet = observe(text,fields)
        require(self.world.tick==tick, 'capture advanced physics')
        return packet

    def advance(self, cmd):
        raw = cmd.astype('<f4',copy=False).tobytes()
        require(raw==self.selected[len(self.actual)%H] and self.world.tick==len(self.actual),
                'changed OSC row or skipped tick')
        self.state = self.world.step(cmd)
        # Inspect a second measurement at the actuator boundary, not a copy in the router.
        require(self.world.tick==len(self.actual)+1 and self.world.last_written==raw and
                cmd.astype('<f4',copy=False).tobytes()==raw, 'unknown or transformed application')
        self.actual.append(raw)
        return self.state

    def submit(self, tick, name, raw):
        import struct
        self.selected = [raw[i:i+28] for i in range(0,len(raw),28)]
        commands = [list(r) for r in struct.iter_unpack('<7f', raw)]
        ticket = self.window.issue('skill' if name=='motor' else 'direct', H, frame=tick)
        reply = self.window.submit(ticket, commands)
        require(reply==self.window.status(ticket) and reply['status']=='completed' and not reply['wall_reached']
                and reply['acknowledged']==reply['executed']==H and self.window.tick==tick+H,
                'unconfirmed or late execution')
        return [sha(x) for x in self.actual[-H:]]


def partition(packets):
    groups = {}
    for arm in ARMS:
        obj = packets[arm]
        key = obj.digest()
        if key in groups:
            require(obj==packets[groups[key][0]], 'packet collision')
        groups.setdefault(key,[]).append(arm)
    return groups


def evaluate(worker, mode, packet, owners, ledger, group, seen, tick, cut, now):
    key,data = worker.prepare(packet, mode)
    require(valid(key) and type(data) is bytes and data and key not in seen, 'invalid or repeated query')
    require((mode,sha(data)) not in seen, 'repeated model-facing bytes')
    seen.update([key,(mode,sha(data))])
    now()
    close = ledger.claim(key,group,None if tick==N else tick,data)
    start = now()
    response = worker.exchange(data,cut)
    elapsed = now()-start
    require(type(response) is bytes and 0<len(response)<=1024*1024, 'missing reply')
    close(response)
    choice, block, model_ns = worker.decode(response)
    require(model_ns is None or type(model_ns) is int and 0<model_ns<=elapsed, 'invalid nested compute time')
    require(choice is None if mode=='motor' else type(choice) is bool, 'invalid authority field')
    if mode=='done':
        require(block is None, 'cannot write after completion')
        raw, rows = None, None
    else:
        raw = actions(block,horizon=H).astype('<f4',copy=False).tobytes()
        rows = [sha(raw[i:i+28]) for i in range(0,len(raw),28)]
    return raw, dict(mode=mode, key=key, packet=packet.digest(), beneficiaries=owners,
                     input=sha(data), response=sha(response), choice=choice, rows=rows, block=sha(raw) if raw else None,
                     exchange_ns=elapsed, model_ns=model_ns)


def _measure(reg, text, worlds, workers, ledger, guard, *, clock=perf_counter_ns):
    """Run one already-claimed four-world session. Only execute() may open real worlds.

    A serialized barrier includes all waits (even unused proposals and sibling calls).
    The external launcher must enforce timeouts on blocking IO and release all resources
    on any exception. The completion status stays unknown if execution is interrupted.
    """
    start = last = clock()
    cut = start+LIMIT_NS
    require(type(last) is int and last>=0, 'invalid initial clock')
    def now():
        nonlocal last
        guard()
        current = clock()
        require(type(current) is int and last<=current<cut, 'clock reversal or deadline')
        last = current
        return current
    require(set(worlds)==set(ARMS) and len({id(w) for w in worlds.values()})==4, 'four independent worlds required')
    lanes = {a:Lane(worlds[a],text,now,cut-now()) for a in ARMS}
    rounds, seen = [],set()
    prefixes = {a:[] for a in ARMS}
    for tick in range(0,N+int(reg['reports']),H):
        entry = dict(tick=tick, captures={}, calls=[], dispatch={})
        packets = {}
        for arm,lane in lanes.items():
            t = now()
            packet = packets[arm] = lane.snapshot(text,tick)
            entry['captures'][arm] = dict(packet=packet.digest(), channels=[sha(x) for x in packet[1:]], ns=now()-t)
        # Identical action history at this reset must still mean identical observation.
        for i,a in enumerate(ARMS):
            for b in ARMS[:i]:
                require(prefixes[a]!=prefixes[b] or packets[a]==packets[b], 'unexplained state divergence')
        answers = {}
        for _,owners in partition(packets).items():
            for role in (ROLES if tick<N else ('done',)):
                worker = workers['brain' if role=='done' else role]
                raw, call = evaluate(worker,role,packets[owners[0]],owners,ledger,reg['group'],seen,tick,cut,now)
                entry['calls'].append(call)
                for arm in owners:
                    answers[arm,role] = (raw,call['choice'])
        # Neither writer can influence the other proposal or change an already sent tick.
        if tick<N:
            for arm,lane in lanes.items():
                t = now()
                use = writer(arm,tick//H,lane.opening,answers[arm,'brain'][1])
                if tick%(2*H)==0:
                    lane.opening = use
                applied = lane.submit(tick,use,answers[arm,use][0])
                prefixes[arm].extend(applied)
                entry['dispatch'][arm] = dict(writer=use, applied=applied,
                                              block=sha(b''.join(lane.actual[-H:])), ns=now()-t)
        rounds.append(entry)
    require(all(w.window.tick==w.world.tick==N for w in lanes.values()), 'incomplete physical trace')
    return dict(reg=pin(reg), rounds=rounds, wall_ns=now()-start,
                grants={a:l.window.grants for a,l in lanes.items()},
                camera={a:dict(requests=l.frames.requests, captures=l.frames.captures, hits=l.frames.hits,
                               ns=l.frames.wait_ns) for a,l in lanes.items()},
                commands={a:sha(b''.join(l.actual)) for a,l in lanes.items()})


def execute(reg, expected, text, open_world, workers, ledger, guard, *, clock=perf_counter_ns):
    """The organizer must separately gate service, reset and replay side effects.

    open_world(arm, trial_key) -> one-shot context manager for an independent reset.
    Check reset/first-screen inside the world before delivering any sensory bytes.
    ledger.claim(key, owner, offset, bytes) must atomically persist BEFORE returning a
    single-use reply saver. It MUST check original policy namespaces and old attempts.
    """
    require(pin(reg)==expected and reg==register(reg['request'],reg['screen'],text,reg['brain'],reg['motor'],
            reports=reg['reports']) and set(workers)==set(ROLES) and
            all(workers[k].identity==reg[k] for k in ROLES), 'unauthorized session')
    guard()
    group = reg['group']
    finish = ledger.claim(group,group,None,encode(reg))
    with ExitStack() as stack:
        worlds, closers = {},{}
        for arm in ARMS:
            key = reg['trials'][arm]
            guard()
            closers[arm] = ledger.claim(key,group,None,encode([reg['request'],arm]))
            guard()
            worlds[arm] = stack.enter_context(open_world(arm,key))
        trace = _measure(reg,text,worlds,workers,ledger,guard,clock=clock)
        audit(reg,trace)
    for arm,close in closers.items():
        close(encode(dict(measurement=pin(trace),commands=trace['commands'][arm])))
    finish(encode(dict(measurement=pin(trace))))
    return trace


def audit(reg, trace):
    """Rebuild eligibility, permissions, application and charges independently of the router.

    This is a transport audit, not proof of model identity, actuator state, or success.
    The organizer separately authenticates the supplied trace and the model ledgers.
    """
    rounds = trace['rounds']
    require(set(trace)=={'reg','rounds','wall_ns','grants','camera','commands'} and
            trace['reg']==pin(reg) and reg['version']==VERSION and type(reg['reports']) is bool and
            type(rounds) is list and len(rounds)==N//H+int(reg['reports']) and
            all(set(trace[k])==set(ARMS) for k in ('camera','grants','commands')) and
            all(valid(k) for k in trace['commands'].values()), 'incomplete control trace')
    def ns(t):
        require(type(t) is int and 0<t<LIMIT_NS, 'bad clock')
        return t
    seen, bodies = set(), set()
    sequence = {a:[] for a in ARMS}
    queries = {r:[] for r in (*ROLES,'done')}
    claimed = {a:None for a in ARMS}
    capture = {a:0 for a in ARMS}
    dispatch = {a:0 for a in ARMS}
    wait = {a:0 for a in ARMS}
    for i,entry in enumerate(rounds):
        tick = i*H
        report = tick==N
        require(set(entry)=={'tick','captures','calls','dispatch'} and type(entry['tick']) is int and
                entry['tick']==tick and set(entry['captures'])==set(ARMS) and
                set(entry['dispatch'])==(set() if report else set(ARMS)), 'skipped turn or late write')
        groups = {}
        for j,a in enumerate(ARMS):
            observation = entry['captures'][a]
            question = observation['packet']
            require(set(observation)=={'packet','ns','channels'} and valid(question) and
                    len(observation['channels'])==3 and all(map(valid,observation['channels'])) and
                    question==pin([reg['text'],*observation['channels']]), 'wrong initial or current observation')
            capture[a] += ns(observation['ns'])
            for b in ARMS[:j]:
                if all(x['applied']==y['applied'] for x,y in zip(sequence[a],sequence[b],strict=True)):
                    require(question==entry['captures'][b]['packet'], 'sensor changed before motion diverged')
            groups.setdefault(question,[]).append(a)
        expected = [(q,owners,role) for q,owners in groups.items() for role in (('done',) if report else ROLES)]
        require(len(entry['calls'])==len(expected), 'missing or extra physical call')
        proposals = {}
        for call,(q,owners,role) in zip(entry['calls'],expected,strict=True):
            require(set(call)=={'packet','mode','beneficiaries','key','input','response','choice','rows','block',
                                'model_ns','exchange_ns'} and call['mode']==role and call['packet']==q and
                    call['beneficiaries']==owners and all(valid(call[k]) for k in ('key','input','response')) and
                    call['key'] not in seen and (role,call['input']) not in bodies, 'changed fan-out or repeat')
            seen.add(call['key'])
            bodies.add((role,call['input']))
            queries[role].append(call)
            elapsed = ns(call['exchange_ns'])
            require(call['model_ns'] is None or ns(call['model_ns'])<=elapsed, 'worker outside exchange')
            require(call['choice'] is None if role=='motor' else type(call['choice']) is bool, 'invalid decision')
            if report:
                require(call['rows'] is call['block'] is None,'terminal declaration has commands')
            else:
                require(type(call['rows']) is list and len(call['rows'])==H and all(map(valid,call['rows']))
                        and valid(call['block']),
                        'bad proposed rows')
            for a in owners:
                wait[a] += elapsed
                if report:
                    claimed[a] = call['choice']
                else:
                    proposals[a,role] = call
        if report:
            continue
        for a in ARMS:
            send = entry['dispatch'][a]
            dispatch[a] += ns(send['ns'])
            want = proposals[a,'brain']['choice']
            opening = sequence[a][-1]['want'] if i%2 else want
            can_take = bool(i%2 and opening and a in ('fixed','adaptive'))
            asked = can_take and not want
            use_motor = a=='motor' or a in ('fixed','adaptive') and opening and not (a=='adaptive' and asked)
            actual = 'motor' if use_motor else 'brain'
            require(set(send)=={'writer','applied','ns','block'} and send['writer']==actual and
                    send['block']==proposals[a,actual]['block'] and send['applied']==proposals[a,actual]['rows'],
                    'wrong permission or changed command')
            sequence[a].append(dict(writer=actual, want=want, can_take=can_take, asked=asked,
                                    took=asked and a=='adaptive', applied=send['applied'],
                                    different=proposals[a,'brain']['rows']!=proposals[a,'motor']['rows']))
    costs = {}
    for role,calls in queries.items():
        timed = [c['model_ns'] for c in calls if c['model_ns'] is not None]
        costs[role] = dict(calls=len(calls), deliveries=sum(len(c['beneficiaries']) for c in calls),
                           exchange_ns=sum(c['exchange_ns'] for c in calls), timed=len(timed),
                           model_ns=sum(timed) if timed and len(timed)==len(calls) else None)
    total = sum(r['exchange_ns'] for r in costs.values())
    other = ns(trace['wall_ns'])-sum(capture.values())-total-sum(dispatch.values())
    require(other>=0, 'charges exceed wall')
    arms = {}
    for a,seq in sequence.items():
        grants, next_writer = [],[]
        for i,x in enumerate(seq):
            if x['writer']=='motor':
                end = (i+1)*H
                grants.append(dict(start=end-H,end=end,limit=end,reason='completed',remaining=N-end,
                                   returned=True,physical_can_act=end<N))
                next_writer.append(seq[i+1]['writer'] if end<N else 'end')
        require(encode(trace['grants'][a])==encode(grants),'missing or delayed hand-back')
        cam = trace['camera'][a]
        require(encode(cam)==encode(dict(requests=2*len(rounds),captures=2*len(rounds),hits=0,ns=cam['ns']))
                and ns(cam['ns'])<=capture[a], 'unexpected reread or camera cost')
        arms[a] = dict(returns=len(grants), redelegations=next_writer.count('motor'),
                       terminal_returns=next_writer.count('end'), to_brain=next_writer.count('brain'),
                       offered=sum(x['can_take'] for x in seq), requested=sum(x['asked'] for x in seq),
                       reclaimed=sum(x['took'] for x in seq), changed=sum(x['took'] and x['different'] for x in seq),
                       done=claimed[a], capture_ns=capture[a],camera_ns=cam['ns'], dispatch_ns=dispatch[a],
                       own_exchange_ns=wait[a], sibling_exchange_ns=total-wait[a])
    fixed, adaptive = sequence['fixed'], sequence['adaptive']
    first_writer = next((i*H for i,(x,y) in enumerate(zip(fixed,adaptive)) if x['writer']!=y['writer']),None)
    first_change = next((i*H+j for i,(x,y) in enumerate(zip(fixed,adaptive))
                         for j,(u,v) in enumerate(zip(x['applied'],y['applied'])) if u!=v),None)
    require(first_change is None or first_writer is not None and first_writer<=first_change, 'unexplained commands')
    return dict(arms=arms, costs=costs, first_writer_tick=first_writer, first_action_tick=first_change,
                wall_ns=trace['wall_ns'], exchange_ns=total, other_ns=other, sim_ns_per_arm=N*50_000_000,
                score=None, pace=None)
