"""AT03b. Reuse AT03a measurements, simulate only previously unmeasured starts."""
from __future__ import annotations

import argparse
from collections import Counter
import concurrent.futures as cf
import hashlib
import json
import os
from pathlib import Path
import traceback

import articulation_gate as gate
from bank_audit import HERE, encode, need, sha
from native_reset import configure, engine, save
from reset_census import prior

art = gate.art
PROTOCOL = 'AT03b-articulation-census-v1'
PILOT = '99ae87e07225cde1c3367e40a8c75902f475a0d67cd4d9166aa6d2eb1c1d15e7'


def inputs():
    for path, digest in ((HERE/'articulation.json',PILOT),
                         (Path(gate.__file__),'37bd7bcdad4a8638ce8b34a61cf9a3d4a5a6d86aa36ef25609772bc5e87a0fab'),
                         (Path(art.__file__),'838c5d75a5602608d3169f8d343e9dc46b6ad0ede1873d6a7b949b96b680cf8f')):
        need(sha(path.read_bytes().replace(b'\r\n',b'\n')) == digest, 'AT03a artifact drift')
    pilot = json.loads((HERE/'articulation.json').read_bytes())
    need(gate.report(pilot['bank'],pilot['rows']) == pilot, 'AT03a mismatch')
    manifest = hashlib.sha256()
    for m,_ in art.rows():
        manifest.update(encode(m)+b'\n')
    need(manifest.hexdigest() == pilot['bank']['manifest_sha256'], 'wrong roster')
    reused = {s.id:r for (s,_),r in zip(gate.pilot(),pilot['rows'],strict=True)}
    starts = [s for s in art.starts() if s.id not in reused]
    need(len(reused) == 12 and len({s.id for s in starts}) == len(starts) == 468, 'exclusion error')
    return reused,starts


def program(s):
    return next(x for x in s.programs() if len(x)==2)


def one(job):
    k, s, root = job
    folder = root/f'{k:03d}'
    folder.mkdir()
    m,text = s.compile(program(s))
    p = folder/'task.bddl'
    p.write_bytes(text.encode())
    row = dict(request_id=m['request_id'])
    env = None
    try:
        env = engine(p,m['seed'])
        row.update(gate.inspect(env,s,program(s),m))
    except Exception as ex:
        (folder/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
        row.update(exception=type(ex).__name__)
    finally:
        if env is not None:
            env.close()
    save(folder/'measurement.json',row)
    return row


def report(reused, starts, rows):
    need(len(rows)==len(starts)==468, 'incomplete measurements')
    records = dict(reused)
    for s,row in zip(starts,rows,strict=True):
        need(s.id not in records, 'pilot overlap')
        records[s.id] = row
    failures = {}
    eligible = []
    by_context = {}
    endpoints,programs,graphs,operations = set(),set(),set(),set()
    counts = Counter()
    for s in art.starts():
        row = records[s.id]
        why = gate.checks(s,program(s),row)
        for group in (s.scene.room, 'opened_'+s.opened, 'knob_'+('on' if s.knob_on else 'off')):
            counter = by_context.setdefault(group,dict(eligible=0,total=0))
            counter['total'] += 1
            counter['eligible'] += int(not why)
        if why:
            failures[s.id] = why
            continue
        eligible.append(s.id)
        graphs.add(s.scene.id)
        for actions in s.programs():
            counts[len(actions)] += 1
            programs.add((s.scene.id,actions))
            op = tuple(sorted(actions))
            operations.add(op)
            endpoints.add((s.scene.id,op))
    need(len(eligible)+len(failures)==len(records)==480 and set(eligible).isdisjoint(failures), 'coverage')
    summary = dict(starts=480,reused=12,new=468,eligible=len(eligible),exceptions=sum('exception' in v for v in failures.values()),
                   graphs=len(graphs),scene_endpoints=len(endpoints),operation_sets=len(operations),
                   scene_programs=len(programs),single_requests=counts[1],ordered_requests=counts[2],
                   policy_calls=0,by_context=by_context)
    return dict(protocol=PROTOCOL, pilot_sha256=PILOT, summary=summary, eligible_ids=eligible, failures=failures, new_rows=rows)


def run(root, reused, starts, workers):
    root.mkdir(parents=True,exist_ok=False)
    os.environ.update(OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    need(configure(root) == prior()['stack'], 'different simulator')
    save(root/'schedule.json', [s.id for s in starts])
    print('START',PROTOCOL,len(starts),flush=True)
    with cf.ProcessPoolExecutor(max_workers=workers) as pool:
        rows = []
        for row in pool.map(one,((k,s,root) for k,s in enumerate(starts)),chunksize=1):
            rows.append(row)
            if len(rows)%40 == 0:
                print('Recorded',len(rows),flush=True)
    doc = report(reused,starts,rows)
    save(root/'fixture_census.json',doc)
    print(doc['summary'])
    return 2 if doc['summary']['exceptions'] else 0


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group(required=True)
    action.add_argument('--run',type=Path)
    action.add_argument('--verify',type=Path)
    p.add_argument('--workers',type=int,choices=range(1,5),default=4)
    args = p.parse_args()
    reused,starts = inputs()
    if args.run:
        raise SystemExit(run(args.run.resolve(),reused,starts,args.workers))
    raw = args.verify.read_bytes().replace(b'\r\n',b'\n')
    if args.verify.resolve() == HERE/'fixture_census.json':
        need(sha(raw) == '0ed7b4d6089e4af0f2dac4c04ebc8c2b0ac7f43f9dc1be898876b1107929e3c4', 'published receipt changed')
    doc = report(reused, starts, json.loads(raw)['new_rows'])
    need(encode(doc)+b'\n'==raw,'receipt mismatch')
    print(sha(raw),doc['summary'])
