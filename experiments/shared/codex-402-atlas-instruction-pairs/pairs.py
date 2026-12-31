"""Portable trusted host: qualify both instructions, never count rejudging as a rollout."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import vla_diag_atlas_depth_alignment as mover
import vla_diag_atlas_distractor_alignment as transfer
import vla_diag_atlas_ordered_alignment as sequence
import vla_diag_atlas_reference_clearance as reference
from vla_diag_atlas import canonical, sha

VERSION = 'atlas-three-instruction-pairs-v1'
TASKS = {'367':mover,'373':transfer,'389':sequence,'400':reference}
AXIS = {'367':'mover','373':'mover','389':'order','400':'reference'}
need = mover.need


def digest(value):
    return sha(canonical(value))


def valid(value):
    return type(value) is str and len(value)==64 and all(c in '0123456789abcdef' for c in value)


def read(file):
    def unique(fields):
        data = dict(fields)
        need(len(data) == len(fields), 'repeated JSON field')
        return data
    return json.loads(file.read_bytes(),object_pairs_hook=unique)


def save(path, data):
    with path.open('xb') as out:
        out.write((canonical(data)+'\n').encode('ascii'))


def make(code, i, screen):
    mod = TASKS[code]
    jobs = [mod.generate(i,j)[0] for j in (0,1)]
    a,b = jobs
    need(all(a[k] == b[k] for k in ('room','seed','items')) and a['instruction'] != b['instruction'],
         'not a matched pair')
    return dict(id=f'{code}-{i:02d}', code=code, index=i, seed=a['seed'], axis=AXIS[code], room=a['room'],
                items=a['items'], ticks=mod.TICKS, wall_limit_ns=mod.WALL_NS, hz=20, screen=screen,
                requests=[j['request'] for j in jobs], bddl=[j['bddl'] for j in jobs],
                meanings=[j['semantic'] for j in jobs])


def inventory(starts):
    axes = {}
    groups = {}
    for s in starts:
        groups.setdefault(s['axis'],[]).append(s)
    def semantics(rows):
        # Single moves use (mover, reference); ordered moves use (first, second, reference).
        return {tuple(x) for s in rows for x in s['meanings']}
    def count(rows):
        return dict(starts=len(rows), requests=2*len(rows), meanings=len(semantics(rows)),
                    surfaces=len({s['room'] for s in rows}),
                    graphs=len({(s['room'],*sorted(s['items'])) for s in rows}))
    for k,v in groups.items():
        axes[k] = count(v)
    common = semantics(groups.get('mover',[])) & semantics(groups.get('reference',[]))
    return dict(count(starts), axes=axes, shared_single_moves=[list(m) for m in sorted(common)],
                by_source=dict(Counter(s['code'] for s in starts)))


def validate(cat):
    rows = cat['starts']
    need(cat['version']==VERSION and type(rows) is list and rows and
         canonical(cat['inventory']) == canonical(inventory(rows)), 'invalid catalog')
    need(sorted(set(s['id'] for s in rows)) == [s['id'] for s in rows], 'repeated or unordered starts')
    for s in rows:
        need(s['code'] in TASKS and canonical(s)==canonical(make(s['code'],s['index'],s['screen'])),
             'changed task, seed, BDDL or instruction')
        start = s['screen']['start']
        need(valid(start['reset']) and valid(start['end']) and valid(s['screen']['mask']) and
             set(s['screen']['rgb']) == {'agentview','robot0_eye_in_hand'} and
             all(valid(x) for x in s['screen']['rgb'].values()), 'wrong reset or cameras')
    need(len({q for s in rows for q in s['requests']}) == 2*len(rows) and
         len({s['seed'] for s in rows}) == len({s['screen']['start']['reset'] for s in rows}) == len(rows),
         'duplicated layouts or requests')
    return cat


def load(pin):
    path = HERE/'catalog.json'
    need(sha256(path.read_bytes()).hexdigest()==pin, 'wrong trusted catalog hash')
    return validate(read(path))


def select(cat, ids):
    starts = {s['id']:s for s in cat['starts']}
    if ids is None:
        return list(starts.values())
    need(type(ids) is list and ids and len(ids) == len(set(ids)) and all(k in starts for k in ids),
         'missing, repeated or unqualified pair')
    return [starts[k] for k in sorted(ids)]


def registration(cat, actor, ids=None):
    need(valid(actor), 'need participant and configuration SHA-256')
    starts = select(cat,ids)
    jobs = []
    for s in starts:
        for j,q in enumerate(s['requests']):
            # A subset may not mint a fresh key for an existing question.
            jobs.append(dict(pair=s['id'], side=j, request=q, key=digest([VERSION,actor,q]),
                             bddl=s['bddl'][j], seed=s['seed'], screen=digest(s['screen'])))
    return dict(version=VERSION,catalog=digest(cat),actor=actor,jobs=jobs)


def export(cat, dest, ids=None):
    starts = select(cat,ids)
    dest.mkdir(exist_ok=False)
    for s in starts:
        folder = dest/s['id']
        folder.mkdir()
        save(folder/'binding.json',s)
        for j in (0,1):
            job,text = TASKS[s['code']].generate(s['index'],j)
            need(sha(text) == s['bddl'][j] and job['request'] == s['requests'][j], 'bad export')
            for suffix,value in [('bddl',text),('txt',job['instruction']+'\n')]:
                with (folder/f'{j}.{suffix}').open('xb') as out:
                    out.write(value.encode('utf8'))
    return inventory(starts)


def record(job, *, screen, signals, sim_us, wall_ns, wait_ns):
    """Use an independently measured screen, not the catalog itself."""
    need(digest(screen) == job['screen'], 'unmatched actual reset')
    return dict(binding=job,signals=signals,sim_us=sim_us,wall_ns=wall_ns,wait_ns=wait_ns)


def judge(s, side, rows):
    mod = TASKS[s['code']]
    g = s['screen']['start']
    gaps = g['gap_um'] if s['axis']=='mover' else g['gaps_um']
    own, reverse = (mod.score(rows,gaps,j) for j in (side,1-side))
    need(not (own['strict'] and reverse['strict']), 'mutually exclusive instructions both passed')
    return own,reverse


def score(cat, actor, ids, commitment, ledger, seal):
    reg = registration(cat,actor,ids)
    need(digest(reg) == commitment and set(ledger) == {'registration','records'} and digest(ledger) == seal and
         canonical(ledger['registration']) == canonical(reg), 'invalid registration or closure')
    starts = select(cat,ids)
    records = ledger['records']
    need(type(records) is list and len(records) == len(reg['jobs']), 'incomplete panel')
    rows, pairs = [], []
    for k,(r,j) in enumerate(zip(records,reg['jobs'],strict=True)):
        s = starts[k//2]
        need(set(r)=={'binding','signals','sim_us','wall_ns','wait_ns'} and
             canonical(r['binding']) == canonical(j), 'incorrect instruction, order or binding')
        need(all(type(r[key]) is int for key in ('sim_us','wall_ns','wait_ns')) and
             r['sim_us'] == s['ticks']*50000 and 0 < r['wall_ns'] < s['wall_limit_ns'] and
             0 <= r['wait_ns'] <= r['wall_ns'], 'invalid physical or wall clock')
        own,rev = judge(s,j['side'],r['signals'])
        done = j['side'] if own['strict'] else 1-j['side'] if rev['strict'] else None
        rows.append(dict(key=j['key'],pair=s['id'],axis=s['axis'],side=j['side'],assigned=own,
                         swapped_read_only=rev,completed=done,wall_ns=r['wall_ns'],wait_ns=r['wait_ns'],
                         sim_ns=r['sim_us']*1000,wall_minus_sim_ns=r['wall_ns']-r['sim_us']*1000))
        if k%2:
            a,b = rows[-2:]
            signature = ''.join('?' if v['completed'] is None else str(v['completed']) for v in (a,b))
            pairs.append(dict(pair=s['id'],axis=s['axis'],signature=signature,
                              both_relation=all(x['assigned']['relation20'] for x in (a,b))))
    axes = {}
    for axis in sorted({p['axis'] for p in pairs}):
        sub = [r for r in rows if r['axis']==axis]
        group = [p for p in pairs if p['axis']==axis]
        patterns = Counter(p['signature'] for p in group)
        axes[axis] = dict(requests=len(sub), starts=len(group), signatures=dict(patterns),
                          both=patterns['01'], neither_correct=sum(p['signature'][0]!='0' and p['signature'][1]!='1' for p in group),
                          at_least_one=sum(p['signature'][0]=='0' or p['signature'][1]=='1' for p in group),
                          same_side=patterns['00']+patterns['11'], both_relation=sum(p['both_relation'] for p in group),
                          opposite=sum(r['swapped_read_only']['strict'] for r in sub),
                          **{k:sum(r['assigned'][k] for r in sub) for k in ('relation20','released20','strict','low_impact')},
                          **{k:sum(r[k] for r in sub) for k in ('wall_ns','wait_ns','sim_ns','wall_minus_sim_ns')})
    return dict(version=VERSION,actor=actor,commitment=commitment,seal=seal,certified=False,
                subset=len(starts)!=len(cat['starts']),inventory=inventory(starts),axes=axes,pairs=pairs,rows=rows)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pin',required=True)
    cli.add_argument('--pair',action='append',help='complete pair ID; repeat to select a subset')
    commands = cli.add_subparsers(dest='command',required=True)
    commands.add_parser('list')
    commands.add_parser('example')
    commands.add_parser('export').add_argument('dest',type=Path)
    commands.add_parser('register').add_argument('actor')
    grade = commands.add_parser('score')
    grade.add_argument('ledger',type=Path)
    for field in ('actor','commitment','seal'):
        grade.add_argument('--'+field,required=True)
    args = cli.parse_args()
    book = load(args.pin)
    if args.command == 'list':
        starts = select(book,args.pair)
        result = dict(inventory=inventory(starts),ids=[s['id'] for s in starts])
    elif args.command == 'export':
        result = export(book,args.dest,args.pair)
    elif args.command == 'register':
        reg = registration(book,args.actor,args.pair)
        result = dict(registration=reg,commitment=digest(reg))
    elif args.command == 'example':
        need(args.pair is None, 'example has its own fixed subset')
        example = read(HERE/'example.json')
        need(digest(example) == book['example'], 'changed control evidence')
        # Only the physical qualification verdicts are illustrated. No fictitious model waits.
        result = []
        for item in example:
            s, = select(book,[item['id']])
            labels = [judge(s,j,item['signals'][j]) for j in (0,1)]
            need(all(a['strict'] and not b['strict'] for a,b in labels), 'invalid witness')
            result.append(dict(pair=s['id'],strict=2,opposite=0,policy_score=None))
    else:
        result = score(book,args.actor,args.pair,args.commitment,read(args.ledger),args.seal)
    print(canonical(result))
