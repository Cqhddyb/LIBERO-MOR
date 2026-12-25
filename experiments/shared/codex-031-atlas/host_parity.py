"""AT08c: check a fresh host against the screened AT02a subset, before loading a policy."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import platform
import re
import traceback

from bank_audit import HERE, encode, need, sha
from native_reset import configure, engine, observe, pairs, save
from reset_census import prior

PROTOCOL = 'AT08c-idle-runtime-and-parity-v1'
SCREEN = '11df41c2eb6cf99d16225da8e29eeaa61a6c4bc6cbd6579fce5fabf9f63da41d'


def selection():
    base = prior()
    raw = (HERE/'sightlines.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==SCREEN, 'wrong upstream screen')
    screen = json.loads(raw)['summary']['screened_indices']
    jobs = [(s,i,r['branches'][0]) for (s,i),r in zip(pairs(),base['rows'],strict=True) if i in screen[s.id]]
    need(len(jobs)==18 and len({s.id for s,i,r in jobs})==18, 'unexpected composition')
    return jobs


def report(rows, stack):
    need(set(stack)=={'mujoco','robosuite','numpy','bddl','python','system'} and
         stack['system'] in ('Linux','Windows','Darwin') and all(re.fullmatch('[0-9.]+',v)
         for k,v in stack.items() if k!='system'), 'unexpected stack')
    pairs_equal = end = trace = accepted = errors = 0
    for (s,i,b),r in zip(selection(), rows, strict=True):
        need(r['request_id']==s.compile(i,'ap-br')[0]['request_id'], 'wrong request')
        if 'exception' in r:
            need(set(r)=={'request_id','exception'} and re.fullmatch('[A-Za-z_][A-Za-z_0-9]*',r['exception']), 'sensitive error')
            errors += 1
            continue
        need(set(r)=={'request_id','trace','end','passed'} and type(r['passed']) is bool and
             all(re.fullmatch('[0-9a-f]{64}',r[k]) for k in ('trace','end')), 'unexpected data')
        trace += int(r['trace']==b['trace'])
        end += int(r['end']==b['end'])
        accepted += int(r['passed'])
        pairs_equal += int(r['trace']==b['trace'] and r['end']==b['end'] and r['passed'])
    return dict(protocol=PROTOCOL, screen_sha256=SCREEN, stack=stack, rows=rows,
                summary=dict(starts=18,trace_match=trace,end_match=end,host_reset_pass=accepted,
                             joint=pairs_equal, exceptions=errors,policy_runs=0))


def collect(work):
    from native_reset import passed
    work.mkdir(parents=True,exist_ok=False)
    stack = dict(configure(work),python=platform.python_version(),system=platform.system())
    from libero.libero.envs.env_wrapper import ControlEnv  # fail before attempting the roster
    print('Runtime:',stack,flush=True)
    jobs = selection()
    rows = []
    for k,(s,i,b) in enumerate(jobs):
        sub = work/f'{k:02d}'
        sub.mkdir()
        m,text = s.compile(i,'ap-br')
        p = sub/'generated.bddl'
        p.write_bytes(text.encode())
        row = dict(request_id=m['request_id'])
        env = None
        try:
            env = engine(p,m['seed'])
            measured = observe(env,s,m['seed'])
            row.update(trace=measured['trace'],end=measured['end'],passed=bool(passed(measured)))
        except Exception as ex:
            (sub/'failure.txt').write_text(traceback.format_exc(),encoding='utf8')
            row.update(exception=type(ex).__name__)
        finally:
            if env is not None:
                env.close()
        save(sub/'record.json',row)
        rows.append(row)
        print(k, row.get('exception','measured'),flush=True)
    doc = report(rows,stack)
    save(work/'parity.json',doc)
    print(doc['summary'])
    return 0 if doc['summary']['joint']==18 else 2


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    modes=p.add_mutually_exclusive_group(required=True)
    modes.add_argument('--run',type=Path)
    modes.add_argument('--verify',type=Path)
    args=p.parse_args()
    if args.run:
        raise SystemExit(collect(args.run.resolve()))
    raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
    doc=json.loads(raw)
    need(encode(report(doc['rows'],doc['stack']))+b'\n'==raw,'receipt drift')
    print(sha(raw),doc['summary'])
