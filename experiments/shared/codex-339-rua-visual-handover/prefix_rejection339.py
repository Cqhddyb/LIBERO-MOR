"""Reproduce the rejected comparison, not any task score, from transport commitments.

Original execution, failed first replay admission and separate verification stay
immutable. The public projection contains no judgments, private observations or
commands. The default reader never executes a controller or a simulator.
"""
import argparse
from collections import Counter
import gzip
from itertools import combinations
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import finish_motor339 as archive
from finish_motor339 import a, m, gate, pin, read, encode, require, save

PANEL = 'a939b56349341cc71556345ad97e0365254ef15ddd832155fc6240500a0a555a'
TAIL_FILES = '42ee926d81a689faa1b39e69f51afda7505867e78aee84c3b5210be563a4d317'
CAUSE = 'observations or proposals differ under an identical action prefix'
VERSION = 'rejected-transport-prefix-v1'
FIELDS = ('packet','upper','skill','delegate')


def extract(root, logs):
    """Private custodian only. Bind all 64 records and reproduce the original refusal."""
    rows,tail = archive.first_batch(root)
    out = archive.destination(root)
    allowed = {'.json','.npy','.spent','.bddl','.log'}
    files = {p.relative_to(out).as_posix():a.sha(p) for p in out.rglob('*') if p.suffix in allowed and p.is_file()}
    require(len(files)==1152 and pin(files)==TAIL_FILES and read(out/'scope.json')==archive.scope(rows) and
            pin(read(out/'reserved.json'))==a.SPEC, 'changed tail')
    require(a.sha(logs.with_suffix('.log'))=='b539dbfbf29af27153a4f40268a4195549d73a886a3cdc08b8eef540113eb785' and
            a.sha(logs.with_suffix('.err'))=='71d324b75b33456fd2ab58ac55bc6b70016651ce7619e0efdf9e38a3a1484846' and
            logs.with_suffix('.log').read_text().splitlines()==[j['id']+' '+phase+' closed'
                for j in tail for phase in ('online','replay')] and
            CAUSE in logs.with_suffix('.err').read_text() and {p.stem for p in out.glob('*.spent')}==
            {j['key'] for j in tail}, 'wrong exit history')
    for j in tail:
        unit = out/j['id']
        require(read(unit/'issued.json')==j and read(unit/'closed.json')==dict(key=j['key'],exit=0), 'unclosed')
        start,row = gate.collect(out,j)
        m.check_initial(j['request'],start)
        a.inspect_online(unit,j)
        require(a.sha(unit/'online/result.json')==a.sha(unit/'replay/result.json') and
                a.sha(unit/'online/positions.json')==a.sha(unit/'replay/positions.json'), 'changed motion')
        rows.append(row)
    jobs = m.tickets()
    doc = dict(schema=m.SCHEMA,jobs=pin(jobs),starts=m.START,trials=rows)
    require(pin(doc)==PANEL, 'changed whole record')
    for j,r in zip(jobs,rows,strict=True):
        m.inspect(j,r)
    try:
        m.verify(doc,PANEL)
    except ValueError as exc:
        require(str(exc)==CAUSE, 'different rejection')
    else:
        raise ValueError('missing original rejection')
    return dict(schema=VERSION,panel=PANEL,records=[dict(id=r['id'],start=r['start'],wire=r['wire'],
                states=r['online']['state_trace'],row=pin(r),replay=r['replay']) for r in rows])


def contrast(first, second, same):
    """Decision at t is made after t writes. Include t when the first differing command is t."""
    x,y = (item['wire']['rows'] for item in (first,second))
    left,right = ([h for q in side for h in q['applied']] for side in (x,y))
    n = next((i for i,(s,t) in enumerate(zip(left,right,strict=True)) if s!=t),280)
    require(first['start']==second['start'] and first['states'][:n]==second['states'][:n],
            'state mismatch before command changed')
    shared = []
    for q,w in zip(x,y,strict=True):
        t = q['tick']
        if t>n:
            break
        fields = [k for k in (FIELDS if same else ('packet',)) if q[k]!=w[k]]
        shared.append((t,fields))
    errors = [dict(at=t,fields=f) for t,f in shared if f]
    if same:
        try:
            m.oc._contrast(x,y)
        except ValueError as exc:
            require(str(exc)==CAUSE and errors, 'different failure from original reader')
        else:
            require(not errors, 'missed original failure')
    return len(shared),errors


def verify(doc, seal):
    proof = archive.proof()
    jobs = m.tickets()
    require(m.valid(seal) and pin(doc)==seal and set(doc)=={'schema','panel','records'} and doc['schema']==VERSION
            and doc['panel']==PANEL and type(doc['records']) is list and len(doc['records'])==64, 'projection')
    rows = {}
    for i,(reg,r) in enumerate(zip(jobs,doc['records'],strict=True)):
        ref = m.baseline()['starts'][reg['request']]
        require(set(r)=={'id','start','wire','states','row','replay'} and r['id']==reg['id'] and
                r['start']==pin(ref) and m.valid(r['row']) and m.valid(r['replay']) and
                type(r['states']) is list and len(r['states'])==280 and all(map(m.valid,r['states'])), 'wrong record')
        w = r['wire']
        m.oc.audit_arm(reg['registration'],w)
        require(w['key']==reg['key'] and w['arm']==reg['arm'] and w['rows'][0]['packet']==ref['packet'],
                'wrong role, key or handover')
        if i==13:
            require(r['row']==proof['row'] and r['replay']==proof['replay'] and w['key']==proof['key'],
                    'missing supplemental audit')
        rows[r['id']] = r
    require(len(rows)==64 and len({r['row'] for r in rows.values()})==64, 'duplicate')
    tables = {}
    for name,same,count in [('permissions',True,96),('across_banks',False,32)]:
        pairs = queries = 0
        failures,windows = [],set()
        fields = Counter()
        for t,u in combinations(rows,2):
            match = t[:5]==u[:5] if same else t[:4]==u[:4] and t[5]==u[5]
            if not match:
                continue
            arow,brow = rows[t],rows[u]
            size,errors = contrast(arow,brow,same)
            queries+=size
            pairs+=1
            if errors:
                failures.append(dict(left=t,right=u,disagreements=errors))
            for e in errors:
                fields.update(e['fields'])
                tick = e['at']
                commands = [h for q in arow['wire']['rows'] for h in q['applied']]
                windows.add((t[:5] if same else t[:4]+t[5],tick,pin(commands[:tick])))
        require(pairs==count, 'incomplete contrasts')
        tables[name] = dict(pairs=pairs,paired_queries=queries,rejected_pairs=len(failures),
                            distinct_conflicting_contexts=len(windows),pair_queries_with_differences=
                            sum(len(r['disagreements']) for r in failures),field_counts=dict(fields),issues=failures)
    require(tables['permissions']['rejected_pairs']>0, 'rejected example cannot become eligible')
    return dict(schema=VERSION,source=PANEL,projection=seal,original_replay_rejections=1,
                supplement=archive.AUDIT,registrations=len(rows),audit=tables,reason=CAUSE,
                eligible=False,which_sensor=None,participant_score=None,exposure_effect=None)


def load(folder):
    parts = [m.load(folder/f'rejected-{i}.json.gz') for i in (1,2)]
    require(all(set(p)=={'schema','panel','records'} and p['schema']==VERSION and p['panel']==PANEL and
                len(p['records'])==32 for p in parts), 'need two complete parts')
    return dict(parts[0],records=parts[0]['records']+parts[1]['records'])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify',type=Path)
    mode.add_argument('--project',type=Path,help='private custodian only, sealed first batch')
    cli.add_argument('--logs',type=Path)
    cli.add_argument('--out',type=Path)
    cli.add_argument('--pin')
    args = cli.parse_args()
    if args.verify:
        require(not args.logs and not args.out, 'read only')
        result = verify(load(args.verify),args.pin)
        require(encode(result)==encode(read(args.verify/'rejected-card.json')), 'incorrect negative case')
    else:
        require(args.logs and args.out and args.pin==PANEL and not args.out.exists(), 'projection plan')
        doc = extract(args.project.resolve(strict=True),args.logs.resolve())
        result = verify(doc,pin(doc))
        args.out.mkdir(exist_ok=False)
        for i in (1,2):
            half = dict(doc,records=doc['records'][(i-1)*32:i*32])
            with (args.out/f'rejected-{i}.json.gz').open('xb') as f:
                f.write(gzip.compress(encode(half)+b'\n',mtime=0))
        save(args.out/'rejected-card.json',result)
        require(encode(doc)==encode(load(args.out)), 'projection changed')
    print(result['projection'],pin(result), 'rejected: no score')


if __name__=='__main__':
    main()
