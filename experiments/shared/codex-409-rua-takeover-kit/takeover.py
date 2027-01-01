"""Trusted-side one-shot supervisory choice kit. No model, simulator or network imports."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE if (HERE/'vla_diag_rua_contact_decision.py').is_file() else HERE.parents[2]/'scripts'))
import vla_diag_rua_contact_decision as q
from vla_diag_rua_contact_decision import need, pin

LIMIT = 120_000_000_000
SIZE = 256*256*3


def sha(data):
    return sha256(data).hexdigest()


def valid(x):
    return type(x) is str and len(x)==64 and all(c in '0123456789abcdef' for c in x)


def enc(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')


def read(p):
    def unique(items):
        obj = dict(items)
        need(len(items)==len(obj),'repeated field')
        return obj
    return json.loads(Path(p).read_bytes(),object_pairs_hook=unique)


def save(p,obj):
    with Path(p).open('xb') as out:
        out.write(enc(obj)+b'\n')


def cases(panel,anchor):
    need(valid(anchor) and pin(panel)==anchor and panel['version']==q.VERSION and
         valid(panel['plan']) and valid(panel['example']) and valid(panel['archived']), 'different panel')
    rows = panel['rows']
    index = {r['observation']['packets'][1]:r for r in rows}
    request = {(r['pair'],r['side'],r['condition']) for r in rows}
    starts = {r['pair'] for r in rows}
    need(starts and len(rows)==len(index)==len(request)==4*len(starts) and
         request=={(p,s,c) for p in starts for s in (0,1) for c in q.CONDITIONS},'unmatched branch')
    lookup = {}
    for k,r in index.items():
        obs = r['observation']
        need(valid(k) and len(obs['images'])==3 and all(map(valid,obs['images'])), 'bad frame set')
        for v in q.VIEWS:
            for m in q.MAPS:
                text = q.prompt(r['instruction'],v,m,obs['dx_um'])
                header = enc(dict(prompt=text,frames=obs['images']))+b'\n'
                lookup[sha(header)] = (k,v,m,header)
    order = sorted(lookup,key=lambda h:pin([q.VERSION,h]))
    need(len(lookup)==4*len(rows)==len(panel['packets'])==len(set(panel['packets'])) and
         all(map(valid,panel['packets'])), 'wrong packet roster')
    return list(zip(panel['packets'],[lookup[h] for h in order],strict=True))


def register(panel,anchor,actor):
    need(valid(actor) and actor!=panel['archived'],'fresh immutable participant ID required')
    return dict(actor=actor,anchor=anchor,plan=panel['plan'],
                keys=[pin([q.VERSION,actor,p]) for p,_ in cases(panel,anchor)])


def outcomes(rows,actions):
    report = {}
    for cond in q.CONDITIONS:
        subset = [(r,b) for r,b in zip(rows,actions,strict=True) if r['condition']==cond]
        paid = [r['retry' if b else 'keep'] for r,b in subset]
        pairs = Counter(r['pair'] for (r,b),s in zip(subset,paid,strict=True) if s['strict'])
        can_save = [b for r,b in subset if not r['keep']['strict'] and r['retry']['strict']]
        can_lose = [b for r,b in subset if r['keep']['strict'] and not r['retry']['strict']]
        report[cond] = dict(n=len(paid),starts=len(paid)//2,both=sum(n==2 for n in pairs.values()),
            takeover=sum(b for r,b in subset),rescue=[sum(can_save),len(can_save)] if can_save else None,
            damage=[sum(can_lose),len(can_lose)] if can_lose else None,
            **{k:sum(s[k] for s in paid) for k in ('strict','low_impact','opposite','ever_lost','lost_at_end','protected')})
    return report


def score(panel,anchor,doc,actor,seal,commitment=None):
    sample = actor==panel['archived']
    need(valid(actor) and set(doc)=={'actor','panel','records'} and type(doc['records']) is list and
         doc['actor']==actor and doc['panel']==panel['plan'] and pin(doc)==seal, 'bad seal or participant')
    if sample:
        need(commitment is None and seal==panel['example'],'archived ledger differs')
    else:
        need(pin(register(panel,anchor,actor))==commitment,'bad registration')
    index = dict(cases(panel,anchor))
    answers,elapsed = {},[]
    for r in doc['records']:
        need(set(r)=={'packet','value','wait_ns'} and r['packet'] in index and type(r['value']) is bool
             and type(r['wait_ns']) is int and 0<r['wait_ns']<LIMIT,'invalid answer, duplicate or timeout')
        key,v,m,_ = index.pop(r['packet'])
        answers[key,v,m] = r['value']
        elapsed.append(r['wait_ns'])
    need(not index,'missing answer')
    elapsed.sort()
    n = len(elapsed)
    card = q.compare(panel['rows'],answers,outcomes)
    detail = []
    for r in panel['rows']:
        k = r['observation']['packets'][1]
        detail.append(dict(pair=r['pair'],side=r['side'],condition=r['condition'],
            abs_um=abs(r['observation']['dx_um']),keep=r['keep']['strict'],retry=r['retry']['strict'],
            actions={v:[q.decode(answers[k,v,m],m) for m in q.MAPS] for v in q.VIEWS}))
    return dict(actor=actor,panel=doc['panel'],seal=seal,card=card,detail=detail,
                wait=dict(n=n,sum_ns=sum(elapsed),p50_ns=elapsed[(n-1)//2],p95_ns=elapsed[(95*n+99)//100-1],
                          max_ns=elapsed[-1]),physical_rollouts=0,online_pace=None,certified=False)


def run(panel,anchor,actor,commitment,store,load_frames,exchange,clock=perf_counter_ns):
    """One single-use transaction per participant. External isolation and hard deadline required."""
    root = Path(store).resolve(strict=True)
    reserve = register(panel,anchor,actor)
    need(not root.is_relative_to(HERE) and root.is_dir() and pin(reserve)==commitment,
         'need persistent external store and original registration')
    def guard():
        need(not (root/'STOP').exists(),'operator stop')
    guard()
    frozen = {}
    packets = []
    for p,(k,v,m,header) in cases(panel,anchor):
        if k not in frozen:
            frames = tuple(load_frames(k))
            need(len(frames)==3 and all(type(f) is bytes and len(f)==SIZE for f in frames), 'wrong RGB bytes')
            frozen[k] = frames
        frames = frozen[k]
        need(list(map(sha,frames))==json.loads(header)['frames'] and sha(header+b''.join(frames))==p,'pixel drift')
        packets.append((p,header,k))
    guard()
    lane = root/pin([q.VERSION,actor])
    lane.mkdir()
    save(lane/'registration.json',reserve)
    records = []
    for key,(p,header,k) in zip(reserve['keys'],packets,strict=True):
        guard()
        unit = lane/key
        unit.mkdir()
        save(unit/'issued.json',dict(input=p,key=key))
        raw = header+b''.join(frozen[k])
        start = clock()
        response = exchange(raw,120)
        ns = clock()-start
        need(type(response) is bytes and len(response)<=128 and type(ns) is int and 0<ns<LIMIT,'oversize or late')
        with (unit/'reply.bin').open('xb') as out:
            out.write(response)
        value = next((v for v in (True,False) if response in (enc({'feedback':v}),enc({'feedback':v})+b'\n')),None)
        need(value is not None,'expected one canonical tool response')
        r = dict(packet=p,value=value,wait_ns=ns)
        save(unit/'receipt.json',r)
        records.append(r)
    ledger = dict(actor=actor,panel=panel['plan'],records=records)
    seal = pin(ledger)
    score(panel,anchor,ledger,actor,seal,commitment)
    save(lane/'ledger.json',ledger)
    return lane/'ledger.json',seal
