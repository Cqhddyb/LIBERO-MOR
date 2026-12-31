"""Organizer side only. No task metadata or scoring functions cross the worker boundary."""
from functools import lru_cache
from pathlib import Path
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT/'experiments/shared'
sys.path[:0] = [str(ROOT/'scripts'),str(SHARED/'codex-382-rua-same-view-intent')]
import read382 as panel
from read382 import enc, need, old, pin, read, save, sha, task, wire

SOURCE = '1275255c2fff3e7db448ee13523f7b3d0839023138f72074d3cafbc2ccd76ff9'

VERSION = 'same-view-participant-v1'


@lru_cache(None)
def roster():
    p = panel.locked()
    need(pin(p)==SOURCE,'changed prompts or roster')
    return tuple(p['items'])


def register(policy):
    """The organizer, not the model, pins checkpoint, preprocessing, isolation and transport."""
    need(old.valid(policy) and policy not in (SOURCE,old.GATE),'reserved or invalid policy')
    ids = [pin([VERSION,SOURCE,policy,x['key']]) for x in roster()]
    need(len(set(ids))==len(ids)==192,'duplicate request')
    return dict(version=VERSION,panel=SOURCE,policy=policy,keys=ids,limit_ns=old.LIMIT,
                token_cap=wire.CAP,format='RGB8/HWC/256',attempts=1)


def check_plan(plan,digest):
    need(pin(plan)==digest and enc(plan)==enc(register(plan['policy'])),'wrong participant or registration')


def inspect(plan,rows):
    """Evaluate only complete, ordered, organizer-collected records."""
    entries = roster()
    need(type(rows) is list and len(rows)==len(entries)==192,'incomplete panel')
    answers,packets = {},set()
    for x,k,row in zip(entries,plan['keys'],rows,strict=True):
        need(set(row)=={'key','turn','receipt'} and row['key']==k and row['receipt']==pin([k,row['turn']]),
             'changed turn or mixed participants')
        t = row['turn']
        q = tuple(x['case'])
        need(q not in answers and t['packet'] not in packets and t['header']==x['header'],
             'replayed or misplaced answer')
        answers[q] = old.check_turn(t,panel.cue(q),x['images'],'tool')
        packets.add(t['packet'])
    return task.score(panel.INDICES,answers)


def validate(doc,digest,seal):
    need(set(doc)=={'plan','records'} and pin(doc)==seal,'wrong organizer seal')
    check_plan(doc['plan'],digest)
    return inspect(doc['plan'],doc['records'])


def run(plan,digest,registry,admit,load,exchange):
    """Trusted callbacks; run with a single writer and a global, durable consumption log.

    admit(policy, key) must authorize one new attempt with True. load(source) returns
    two immutable RGB8 buffers. Only exchange transmits data to a stateless model;
    it MUST enforce the given timeout. The host independently checks elapsed time.
    A failed send leaves the directory spent. No automatic resume or retry.
    """
    check_plan(plan,digest)
    registry = Path(registry).resolve(strict=True)
    need(registry.is_dir() and not registry.is_relative_to(ROOT),'private registry required')
    root = registry/('intent-'+digest)
    def guard():
        need(not (registry/'STOP').exists() and not (root/'STOP').exists(),'stopped')
    guard()
    root.mkdir(exist_ok=False)
    save(root/'registration.json',plan)
    cache,records = {},[]
    for k,x in zip(plan['keys'],roster(),strict=True):
        guard()
        need(admit(plan['policy'],k) is True,'admission denied')
        dst = root/k
        dst.mkdir()
        save(dst/'spent.json',k)
        source = x['source']
        if source not in cache:
            cache[source] = tuple(load(source))
        frames = cache[source]
        need(len(frames)==2 and all(type(b) is bytes and len(b)==wire.SIZE for b in frames)
             and list(map(sha,frames))==x['images'],'missing or changed camera pair')
        prompt = panel.cue(x['case'])
        packet = wire.packet(prompt,frames)
        guard()
        start = perf_counter_ns()
        reply = exchange(packet,old.LIMIT/1e9)
        wait = perf_counter_ns()-start
        save(dst/'raw.json',reply)
        turn = old.projection(reply,prompt,frames,'tool',wait)
        row = dict(key=k,turn=turn,receipt=pin([k,turn]))
        save(dst/'receipt.json',row)
        records.append(row)
    guard()
    need(len(cache)==48,'source count changed')
    doc = dict(plan=plan,records=records)
    seal = pin(doc)
    validate(doc,digest,seal)
    save(root/'ledger.json',doc)
    return seal
