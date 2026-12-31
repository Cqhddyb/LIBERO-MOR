"""Evaluator SDK for the two-turn mid-reach test. The worker sees only packet bytes.

No loader, subprocess, model, network, or simulator is started by this module.
Only the organizer handles plans, captures, motion logs and independent replays.
"""
from functools import lru_cache
from pathlib import Path
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT/'experiments/shared'
STUDY = SHARED/'codex-380-rua-midreach-card'
sys.path[:0] = [str(ROOT/'scripts'),str(SHARED/'codex-379-rua-midreach-visual-tools')]
import read379 as host
from read379 import task, wire, pin, sha, enc, valid, need, read, cue, LIMIT, TIMES, card

VERSION = 'midreach-supervisor-v1'
PROFILE = 'a832bed57ba42c6c377bb050c2b738b64acb59bdd7bbc0c27c490c92a7704237'


@lru_cache(None)
def roster():
    need(host.lock()==PROFILE,'host or qualification drift')
    order = tuple(q for p in host.PHASES for q in host.ordered(p))
    need(len(order)==len(set(order))==48,'wrong panel')
    return order


def manifest(policy):
    """policy is an independently retained digest of the participant specification."""
    need(valid(policy) and policy not in (PROFILE,host.GATE),'unknown or reserved participant')
    items = []
    for i,j,e in roster():
        q = i,j,e
        k = pin([VERSION,PROFILE,policy,q])
        c = host.controls()[q]
        items.append(dict(index=i,role=j,event=e,key=k,start=pin(c['start']),
                          calls=[host.call_key(k,f) for f in ('tool','aligned')],
                          replay=pin([VERSION,'replay',k]),inputs=c['keep']['images'][:]))
    keys = [v for item in items for v in (item['key'],*item['calls'],item['replay'])]
    need(len(set(keys))==len(keys) and not set(keys).intersection(host.key(q) for q in roster()),
         'ticket collision')
    return dict(schema=VERSION,policy=policy,profile=PROFILE,roster=items,hz=20,horizon=280,wall_ns=LIMIT,
                ticks=TIMES[:],format='RGB8-HWC-256',tools=list(task.TOOLS),token_cap=wire.CAP,attempts=1)


def check_plan(plan,expected):
    need(valid(expected) and pin(plan)==expected and enc(plan)==enc(manifest(plan['policy'])),
         'untrusted participant or altered registration')


def validate(row, q, k):
    """Validate a fresh physical run under its own ticket, not a remapped 379 run."""
    need(set(row)=={'key','images','ticks','read_ns','tool','aligned','motion','trace','wall_ns',
                    'rest_ns','replayed','replay_ns','written'} and row['key']==k and enc(row['ticks'])==enc(TIMES),
         'unknown episode or unaccounted fields')
    frames = row['images']
    c = host.controls()[q]
    need(type(frames) is list and len(frames)==3 and all(valid(v) for v in frames) and
         frames[:2]==c['keep']['images'] and frames[-1] not in frames[:2],'unknown initial or stale terminal frame')
    choice = host.check_turn(row['tool'],cue(q),frames[:2],'tool')
    tool = choice or 'keep'
    claim = host.check_turn(row['aligned'],cue(q,tool),frames,'aligned')
    m,tr = row['motion'],row['trace']
    ref = c[tool]
    need(enc(m)==enc(dict(ref['motion'],key=k)) and enc(tr)==enc(ref['trace']) and
         row['written']==m['commands'] and row['replayed']==pin([m,tr]),'incorrect execution, branch or replay')
    reads = row['read_ns']
    need(type(reads) is list and len(reads)==3 and all(type(v) is int and 0<v<LIMIT for v in
         [*reads,row['wall_ns'],row['rest_ns'],row['replay_ns']]) and
         row['wall_ns']==sum(reads)+row['rest_ns']+row['tool']['wait_ns']+row['aligned']['wait_ns'],
         'missing or extra charges')
    i,j,e = q
    def score(motion):
        return task.judge(motion['signals'],i,e,c['start']['gap_um'])[j]
    own = score(m)
    return dict(index=i,role=j,event=e,condition=task.condition(e,j),tool=choice,claim=claim,
                keep=score(c['keep']['motion'])['strict'],redirect=score(c['redirect']['motion'])['strict'],
                physical=own['strict'],low=own['low_impact'],aligned=abs(own['final_gap_um'])<=20000,
                sustained=own['relation20'],gap_um=own['final_gap_um'],first_target=own['first_target'],
                first_other=own['first_other'],lost=own['lost_at_end'])


class Session:
    """Trusted boundary. `consume` must durably, exclusively mark a key or raise.

    Instantiate BEFORE resetting. Call begin after reset, observe after exactly
    12, 16 and 280 actual writes. A rejected/failed call poisons this session.
    `exchange` is a trusted transport to an isolated, stateless worker. The
    worker receives neither the callback object nor a session reference.
    """
    def __init__(self,plan,expected,position,consume,exchange):
        check_plan(plan,expected)
        need(type(position) is int and 0<=position<len(roster()),'unknown position')
        self.q = roster()[position]
        self.item = manifest(plan['policy'])['roster'][position]
        self.key = self.item['key']
        self.consume,self.exchange = consume,exchange
        self.phase = 'reset'
        self.frames,self.reads,self.turns = [],[],{}
        consume(self.key)

    def _enter(self,phase):
        need(self.phase==phase,'out of order or already consumed')
        self.phase = 'spent'

    def begin(self,start):
        self._enter('reset')
        need(pin(start)==self.item['start'],'wrong physical reset')
        self.start = perf_counter_ns()
        self.phase = 'capture'

    def _elapsed(self):
        elapsed = perf_counter_ns()-self.start
        need(0<elapsed<LIMIT,'expired controller')
        return elapsed

    def observe(self,after_tick,read_rgb):
        """Invoke a single native capture. Returns None, the actual tool, then the declaration."""
        self._enter('capture')
        n = len(self.frames)
        need(type(after_tick) is int and after_tick==TIMES[n],'wrong or repeated tick')
        self._elapsed()
        t = perf_counter_ns()
        frame = read_rgb()
        self.reads.append(perf_counter_ns()-t)
        need(type(frame) is bytes and len(frame)==wire.SIZE,'wrong camera bytes')
        if n<2:
            need(sha(frame)==self.item['inputs'][n],'wrong approach')
        else:
            need(frame not in self.frames,'stale terminal frame')
        self.frames.append(frame)
        if n==0:
            self.phase = 'capture'
            return None
        field = 'tool' if n==1 else 'aligned'
        prompt = cue(self.q) if n==1 else cue(self.q,self.turns['tool']['value'] or 'keep')
        packet = wire.packet(prompt,self.frames)
        self.consume(self.item['calls'][n-1])
        self._elapsed()
        t = perf_counter_ns()
        response = self.exchange(packet)
        wait = perf_counter_ns()-t
        out = host.projection(response,prompt,self.frames,field,wait)
        self.turns[field] = out
        elapsed = self._elapsed()
        if n==1:
            self.phase = 'capture'
            return out['value'] or 'keep'
        self.wall = elapsed
        self.phase = 'replay'
        return out['value']

    def finish(self,motion,trace,applied,replay):
        """`replay` receives only applied bytes; use a different process, no model or RGB."""
        self._enter('replay')
        need(type(applied) is bytes and len(applied)==280*7*4 and sha(applied)==motion['commands'] and
             motion['key']==self.key,'incorrect native tape')
        self.consume(self.item['replay'])
        raw = enc([motion,trace])
        second,events,ns = replay(applied)
        need(second is not motion and events is not trace and enc([second,events])==raw==enc([motion,trace]),
             'replay mismatch')
        row = dict(key=self.key,images=list(map(sha,self.frames)),ticks=TIMES[:],read_ns=self.reads[:],
                   motion=motion,trace=trace,written=sha(applied),replayed=pin([second,events]),replay_ns=ns,
                   wall_ns=self.wall,rest_ns=self.wall-sum(self.reads)-sum(t['wait_ns'] for t in self.turns.values()),
                   **self.turns)
        validate(row,self.q,self.key)
        return row


def inspect(records,plan=None):
    """An external ledger must be verified by `external`, not passed here by the participant."""
    need(type(records) is list and len(records)==len(roster()),'incomplete panel')
    facts = []
    for n,(row,q) in enumerate(zip(records,roster(),strict=True)):
        k = plan['roster'][n]['key'] if plan is not None else host.key(q)
        facts.append(validate(row,q,k))
    need(len({r[f]['packet'] for f in ('tool','aligned') for r in records})==2*len(records), 'reused payload')
    return card.pair(facts)


def external(doc,expected,seal):
    need(set(doc)=={'plan','records'} and valid(seal) and pin(doc)==seal,'wrong independent seal')
    check_plan(doc['plan'],expected)
    return inspect(doc['records'],doc['plan'])
