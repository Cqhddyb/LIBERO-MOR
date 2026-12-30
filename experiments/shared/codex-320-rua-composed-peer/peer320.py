"""Prepare a stateless 8B peer and reconcile its private call receipts with the 316 bridge.

The deployment has exactly three files. Do not put this auditor, any host data, or
any evaluator sources in the participant environment. No task or GPU is started here.
"""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-300-rua-live-split'
sys.path[:0] = [str(OLD),str(HERE.parent/'codex-284-rua-paired-routers'),str(HERE.parents[2]/'scripts')]
import worker300 as worker
from worker300 import pin, sha, need, encode
import exam284 as model
import vla_diag_rua_composed_live as bridge

BASE = 'efa00a217dc99d12166e4723156acd2b1a675bf5ba519258b2fdf9618e27111e'
PROBE = '90fe64583cdf75ce0adb5bb7e5d0e151d811218ca28c956c3819b1d251666b14'


def files():
    source = Path(worker.__file__).read_bytes().replace(b'\r\n',b'\n')
    need(sha(source)==BASE and model.PEER==worker.ORIGIN,'original participant changed')
    # Keep the gate itself. 316 starts with a question, not a protocol-specific hello.
    edits = [(b"('retry_first','second_to_basket')",b"('selection','second_to_basket')"),
             (b"    hello = encode(dict(gate=anchor))+b'\\n'\n"
              b"    need(result['anchor']==anchor and sys.stdin.buffer.readline(1024)==hello,'unrecognized host')\n",
              b"    need(result['anchor']==anchor,'unrecognized participant gate')\n"),
             (b'        channel.write(hello)\n        channel.flush()\n',b'')]
    for old,new in edits:
        need(source.count(old)==1,'unrecognized transport')
        source = source.replace(old,new)
    return {'worker320.py':source,**{n:model.SOURCES[n] for n in ('infer283.py','snapshot.json')}}


def expected():
    old = json.loads((OLD/'gate.json').read_bytes())
    need(worker.gate(old['profile'],old['checks'])==old and old['anchor']==PROBE,'reference gate drift')
    profile = dict(old['profile'],runner=sha(files()['worker320.py']))
    return pin([profile,[dict(d,local_ns=0) for d in old['checks']]])


def identity():
    return dict(version='two-return-8b-peer-v1',deployment={k:sha(v) for k,v in files().items()},
                checkpoint=model.CHECKPOINT,profile=model.PEER,expected_communication=expected())


def gate(record):
    need(set(record)=={'profile','checks','anchor'} and len(record['checks'])==4 and
         record['anchor']==expected() and record['profile']['runner']==sha(files()['worker320.py']) and
         pin([record['profile'],[dict(v,local_ns=0) for v in record['checks']]])==expected(),
         'unmatched communication probe')
    for check in record['checks']:
        worker.check(check)


def read_calls(path,seal):
    raw = path.read_bytes()
    need(sha(raw)==seal,'call archive drift')
    rows = [json.loads(line) for line in raw.splitlines()]
    need(rows and b''.join(encode(d)+b'\n' for d in rows)==raw,'noncanonical worker archive')
    return rows


def reconcile(rows,events,config,calls):
    """Serial only. The caller must separately verify the host ledger and the enrolled executable."""
    need(config['participant']==pin(identity()) and pin(config)==pin(bridge.manifest(
         config['rule'],config['code'],config['participant'],config['peer'])),'different participant')
    summary = bridge.verify(rows,events,config)
    need(summary['peer_calls']==len(calls),'missing or extra call')
    seen = {}
    i = elapsed = 0
    for record in rows:
        user = bridge.host.validate(record['registration'])
        for d in record['receipt']['decisions']:
            text = bridge.host.prompt(user,d['field'])
            _,spec = bridge.describe(text,config['rule'],config['code'])
            for _,question in spec:
                model_call = calls[i]
                worker.check(model_call)
                need(model_call['prompt']==sha(question.encode()),'wrong inner prompt')
                i += 1
    for call,request in zip(calls,(q for e in events for q in e['calls']),strict=True):
        key = request['question']
        need(all(call[k]==request[k] for k in ('question','packet','answer')) and
             call['local_ns']<=request['wait_ns'],'receipt order, packet, answer or time drift')
        code = pin(dict(call,local_ns=0))
        need(seen.setdefault(key,code)==code,'inconsistent repeated model readout')
        elapsed += call['local_ns']
    need(i==len(calls) and elapsed<=summary['peer_exchange_within_wait_ns']<=summary['host_wait_ns'],
         'inconsistent nested clock')
    # The synchronized worker interval also includes image preprocessing and transfers.
    return dict(summary,model_service_within_exchange_ns=elapsed,distinct_questions=len(seen),
                repeated_calls=len(calls)-len(seen),receipts=pin(calls))


def audit(rows,events,config,record,path,seal):
    gate(record)
    return reconcile(rows,events,config,read_calls(path,seal))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prepare',type=Path)
    target = cli.parse_args().prepare
    if target is not None:
        target.mkdir(mode=0o700)
        for name,data in files().items():
            with (target/name).open('xb') as f:
                f.write(data)
    print(json.dumps(dict(peer=pin(identity()),expected=expected(),device_verified=False,score=None)))
