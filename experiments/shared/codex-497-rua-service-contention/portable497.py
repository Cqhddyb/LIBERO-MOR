"""Project the measured fixture onto the external two-file service contract."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]/'scripts')]
from recount497 import read, verify, check, digest, SEAL, REPORT
from vla_diag_rua_queue_audit import audit, SCHEMA, require


def data(doc):
    return (json.dumps(doc,sort_keys=True,separators=(',',':'))+'\n').encode()


def project(lane, i, clock):
    trace = lane['trace']
    origin = lane['origin_ns']
    mask = ['H']*280
    for row in trace['rows']:
        a,n = row['first'],row['count']
        mask[a:a+n] = ['W']*n
    calls = []
    for j,c in enumerate(lane['calls']):
        r = trace['rows'][j]
        calls.append(dict(index=j, start=origin+r['upper'], end=origin+r['answer'],
                          **{k:c[k] for k in ('queued','acquired','invoke','reply','released','slot')}))
    return dict(id=f'lane{i}',clock=clock,first_ns=origin+50_000_000,ticks=''.join(mask),
                requests=len(lane['received']['upper']),calls=calls)


def example(slots):
    raw = read(HERE/'receipt.json')
    require(digest(raw)==SEAL,'wrong source')
    report = verify(raw)
    require(digest(report)==REPORT,'source count differs')
    check(raw,report)
    trial, = [x for x in raw['arms'] if x['slots']==slots]
    card, = [x for x in report['arms'] if x['slots']==slots]
    clock = f'preflight-{slots}'
    spec = dict(schema=SCHEMA,service=report['plan'],clock=clock,slots=slots,
                sessions=[dict(id=f'lane{i}',ticks=280,step_ns=50_000_000) for i in range(3)])
    plan = data(spec)
    pin = sha256(plan).hexdigest()
    ledger = data(dict(plan=pin,sessions=[project(lane,i,clock) for i,lane in enumerate(trial['instances'])]))
    doc = audit(plan,pin,ledger,sha256(ledger).hexdigest())
    for row,prior in zip(doc['sessions'],card['instances'],strict=True):
        orig = prior['upper_holds']
        want = [[n,j,'H'] for j,n,k in prior['deadlines'] if k=='queue_busy']
        require(row['busy_deadlines']==want and row['queue_ns']==prior['queue_ns'] and
                row['worker_ns']==prior['worker_ns'] and row['held']==dict(
                    queue_busy=orig['queue_busy'],queue_unconfirmed=orig['queue_unconfirmed'],worker=orig['worker'],
                    upper_other=orig['sync']+orig['injected']+orig['other'],
                    outside=prior['holds']-prior['pending']['upper']) and
                sum(row['written'].values())==prior['direct']+prior['skill'], 'projection did not match source')
    return (plan,ledger),doc
