"""Rebuild paired sorting tasks from reset, camera and two-direction motion evidence.

Evaluator interface only. Requires no simulator, checkpoint, raw image or network.
This is a supplement, never an implicit change to the 410-task entry roster.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]/'experiments/shared'
KIT = HERE/'codex-307-atlas-sorting-kit'
SCREEN = HERE/'codex-264-atlas-tabletop-sorting'
WITNESS = HERE/'codex-267-atlas-tabletop-witness'
sys.path[:0] = [str(Path(__file__).resolve().parent),str(SCREEN),str(WITNESS)]
import check_views264 as optics
import independent267 as motion
import vla_diag_atlas_entry as entry
import vla_diag_atlas_table_sorting as tables

PILOT = '885943d185078f5916ea4322d6f18478907df69ca0d35eca2f29e5a6d5a72dba'
VERSION = 'atlas-sorting-intersection-v1'
need, encode, pin = optics.need, optics.encode, motion.digest
PARTS = ('pilot','remaining','full')


def sha(raw):
    return sha256(raw).hexdigest()


def partition(total, physical, camera, witnessed):
    """Include every slot once. Screens after reset may overlap in what they reject."""
    need(type(total) is int and total>0, 'bad denominator')
    for source in (physical,camera,witnessed):
        need(type(source) is list and all(type(x) is int and 0<=x<total for x in source)
             and source==sorted(set(source)), 'unordered or duplicate slots')
    cpu, rgb, robot = map(set,(physical,camera,witnessed))
    need((rgb | robot)<=cpu,'restored physics rejection')
    return ['reset_excluded' if i not in cpu else 'admitted' if i in rgb and i in robot else
            'motion_only_failed' if i in rgb else 'camera_only_failed' if i in robot else 'both_failed'
            for i in range(total)]


def select(slots, part):
    need(part in PARTS, 'unknown split')
    return [i for i,state in enumerate(slots) if state=='admitted' and
            (part=='full' or (i<4)==(part=='pilot'))]


def evidence(camera_digest):
    plan = optics.read('plan.json',motion.PARENT)
    cpu = optics.read('cpu.json.gz',motion.CPU)
    first = optics.read('egl_pilot.json',PILOT)
    camera = optics.read('egl.json.gz',camera_digest)
    need(motion.CPU==optics.PARENT and motion.PARENT==optics.PLAN and
         optics.recount(first,True)['eligible']==1 and first['rows']==camera['rows'][:1], 'pilot drift')
    optics.recount(camera,False)
    witness = motion.verify(True)
    registry = motion.load(WITNESS/'plan.json.gz',motion.ROSTER)
    records = motion.load(WITNESS/'pilot.json',motion.PILOT)+motion.load(WITNESS/'rest.json.gz')
    need(pin(records)==witness['receipts'] and registry['source']==pin(cpu), 'motion inputs changed')
    rgb = {v['ticket']['slot']:v for v in camera['rows']}
    need(len(rgb)==len(camera['rows']) and list(rgb)==cpu['passed'], 'missing camera observations')
    proofs = defaultdict(list)
    for i,(task,record) in enumerate(zip(registry['jobs'],records,strict=True)):
        slot = task['slot']
        need(task['request']==plan['jobs'][slot]['tasks'][i%2]['request_id'] and
             task['trace']==cpu['rows'][slot]['branches'][i%2]['state']['trace'] and
             task['end']==cpu['rows'][slot]['branches'][i%2]['state']['end'], 'wrong motion reset')
        proofs[slot].append(dict(request=task['request'],witness=task['key'],replay=record['replay'],
                                 passed=i not in witness['summary']['unconfirmed']))
    need(list(proofs)==cpu['passed'] and all(len(v)==2 for v in proofs.values()),'one-sided motion panel')
    passed = [i for i,v in proofs.items() if all(m['passed'] for m in v)]
    need(passed==witness['summary']['witnessed_slots'], 'witness mismatch')
    states = partition(len(plan['jobs']),cpu['passed'],camera['passed'],passed)
    ledger, counts, surfaces = [], defaultdict(Counter), defaultdict(set)
    requests, bddls = set(), set()
    for i,job in enumerate(plan['jobs']):
        room = tables.SCENES[job['scene']].arena
        counts[room][states[i]] += 1
        row = dict(slot=i,start=job['start_id'],surface=room,status=states[i],
                   physics=cpu['rejected'].get(str(i),[]),
                   camera=None if i not in rgb else camera['rejected'].get(str(i),[]),
                   motion=None if i not in proofs else [x['passed'] for x in proofs[i]])
        ledger.append(row)
        for task in job['tasks']:
            requests.add(task['request_id'])
            bddls.add(task['bddl_sha256'])
            if states[i]=='admitted':
                surfaces[task['semantic_id']].add(room)
    need(len(requests)==len(bddls)==360 and len(ledger)==180 and len(counts)==4 and
         all(sum(x.values())==45 for x in counts.values()), 'lost graph or task')
    hist = {str(i):[0]*5 for i in range(3)}
    for goal,previous in plan['prior_surfaces'].items():
        hist[str(previous)][len(surfaces.get(goal,()))] += 1
    full = select(states,'full')
    need(sum(map(len,surfaces.values()))==2*len(full) and sum(map(sum,hist.values()))==90, 'duplicate goal')
    need(select(states,'pilot')+select(states,'remaining')==full,'split overlap')
    summary = dict(schema=VERSION,inputs=dict(roster=motion.PARENT,physics=motion.CPU,first=PILOT,
                   cameras=camera_digest,witness_plan=motion.ROSTER,replays=witness['receipts']),
                   total_slots=len(states),by_status=dict(Counter(states)),by_room={k:dict(v) for k,v in counts.items()},
                   paired_graphs=len(full),requests=2*len(full),meanings=len(surfaces),by_previous_surfaces=hist,
                   split_sizes={k:2*len(select(states,k)) for k in PARTS},ledger=pin(ledger),
                   policy_trials=0,policy_score=None,authorized=False)
    return summary, ledger, plan, rgb, proofs


def build(camera_digest, part):
    summary, ledger, plan, rgb, proofs = evidence(camera_digest)
    slots = select([x['status'] for x in ledger],part)
    files = {'screening.json':encode(ledger)+b'\n'}
    index, roster = [], {}
    for slot in slots:
        j = plan['jobs'][slot]
        scene = tables.SCENES[j['scene']]
        expected = []
        for k,goal in enumerate(plan['goals']):
            task,text = scene.compile(0,goal)
            request = task['request_id']
            proof = proofs[slot][k]
            need(task['start_id']==j['start_id'] and task['seed']==j['seed'] and task['physical_sha256']==j['physical_sha256']
                 and task['bddl_sha256']==sha(text.encode()) and all(task[n]==v for n,v in j['tasks'][k].items()) and
                 proof['request']==request and proof['passed'] and request not in roster,'wrong goal binding')
            view = rgb[slot]['branches'][k]
            obs = {key:view[key] for key in ('trace','end','rgb')}
            expected.append(obs)
            row = dict(slot=slot,task=task,expected=dict(obs,bddl=task['bddl_sha256'],seed=task['seed']),
                       evidence=proof,control_hz=20,action_ticks=560,reset_ticks=30)
            roster[request] = row
            path = f'{slot:03d}-{k}/'
            raw = encode(row)+b'\n'
            files[path+'request.json'] = raw
            files[path+'episode.bddl'] = text.encode()
            index.append(dict(request=request,path=path,record_sha256=sha(raw),bddl_sha256=sha(text.encode())))
        need(len(expected)==2 and expected[0]==expected[1],'unmatched pair')
    need(len(index)==summary['split_sizes'][part], 'wrong number of requests')
    meta = dict(schema=VERSION,scope=part,summary=pin(summary),screening_sha256=sha(files['screening.json']),
                entries=index,authorized=False)
    files['index.json'] = encode(meta)+b'\n'
    return summary, files, roster


def check_folder(folder, files):
    need(folder.is_dir() and not folder.is_symlink(), 'expected a real kit directory')
    nodes = list(folder.rglob('*'))
    need(not any(p.is_symlink() for p in nodes),'linked files not allowed')
    parents = {Path(n).parent.as_posix() for n in files} - {'.'}
    need({p.relative_to(folder).as_posix() for p in nodes if p.is_dir()}==parents and
         {p.relative_to(folder).as_posix() for p in nodes if not p.is_dir()}==set(files) and
         all((folder/name).is_file() and (folder/name).read_bytes()==raw for name,raw in files.items()),
         'missing, unexpected or altered bytes')


def write_new(folder, files):
    folder.mkdir(mode=0o700)
    for name,raw in files.items():
        path = folder/name
        path.parent.mkdir(mode=0o700,exist_ok=True)
        with path.open('xb') as f:
            f.write(raw)
    check_folder(folder,files)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--part',required=True,choices=PARTS)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--export',type=Path)
    mode.add_argument('--verify',type=Path)
    cli.add_argument('--identity',type=Path)
    cli.add_argument('--claimed',type=Path)
    a = cli.parse_args()
    need((a.identity is None)==(a.claimed is None),'supply both identity and attempted trial keys')
    frozen = json.loads((KIT/'release.json').read_bytes())
    card,files,roster = build(frozen['summary']['inputs']['cameras'],a.part)
    digest = sha(files['index.json'])
    need(pin(card)==pin(frozen['summary']) and digest==frozen['index_sha256'][a.part], 'different release')
    out = dict(summary=card,scope=a.part,requests=len(roster),index_sha256=digest)
    if a.identity:
        out['preview'] = entry.preview(roster,json.loads(a.identity.read_bytes()),json.loads(a.claimed.read_bytes()))
    if a.export:
        write_new(a.export,files)
    if a.verify:
        check_folder(a.verify,files)
    print(json.dumps(out,sort_keys=True,indent=2))


if __name__=='__main__':
    main()
