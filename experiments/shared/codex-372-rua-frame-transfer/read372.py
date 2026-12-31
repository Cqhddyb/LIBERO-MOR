"""Read the matched reset/OSC experiment without a simulator or private action arrays."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fit372 as f
from fit372 import HERE, PHASES, env, fault, file_sha, label, need, pin, read, save, sha, source, task, valid
from policy369 import enc

FIT = '4f3ad8a42d3d25c7420136af6f81371c3269e3f0ed4926a1026b00269a93f7c8'
MODES = fault.MODES
LANES = 4


def fit():
    result = f.validate(f.check_scope(),read(HERE/'fit.json'))
    need(pin(result)==FIT and env.sim.locked()==env.old.PLAN,'changed motor fit or physical host')
    return result


def bank(base,result):
    directory = f.fit_root(base,f.check_scope())
    data = (directory/'heads.bin').read_bytes()
    need(pin(read(directory/'complete.json'))==pin(result)==FIT and sha(data)==result['coefficients'] and
         f.commitments(data)==result['heads'],'private fit drift')
    return data


def plan():
    result = fit()
    rows = []
    for phase,ids in PHASES.items():
        for n,i in enumerate(ids):
            for j in (0,1):
                request = task.generate(i,j)[0]['request']
                for mode in MODES:
                    key = pin([f.VERSION,FIT,request,mode])
                    rows.append(dict(index=i,role=j,slot=label(i,j),mode=mode,phase=phase,lane=(n*2+j)%LANES,key=key))
    need(len(rows)==len({r['key'] for r in rows})==120,'duplicate controls')
    paths = (Path(__file__),HERE/'run372.py')
    return dict(schema=f.VERSION,fit=FIT,scope=result['scope'],sources={p.name:file_sha(p) for p in paths},
                hz=20,ticks=task.TICKS,wall_ns=task.WALL_NS,lanes=LANES,cells=rows)


def lock():
    p = plan()
    need(enc(p)==enc(read(HERE/'plan.json')),'drifted plan')
    return p


def cells(p,phase):
    need(phase in PHASES,'unknown phase')
    return [c for c in p['cells'] if c['phase']==phase]


def permit(p,phase):
    pilot = None if phase=='pilot' else pin(verify(p,'pilot'))
    return dict(plan=pin(p),phase=phase,pilot=pilot,keys=[c['key'] for c in cells(p,phase)])


def route_record(mode,slot,x,result):
    value = fault.observe(mode,x)
    b = f.route(value,result['means'])
    head = result['heads'][3*slot+b]
    attenuated = mode in ('attenuated','combined')
    return dict(observed_um=value,branch=b,proposal=head['proposal'],
                changed=head['changes'] if attenuated else [],
                written=head['attenuated' if attenuated else 'proposal'])


def receipt(row):
    return pin([row[k] for k in ('x_um','step','motion')])


def score(row,c,result):
    need(set(row)=={'key','x_um','route','step','motion','wall_ns','replay_ns','replayed'} and
         row['key']==c['key'] and row['replayed']==receipt(row),'invalid episode or replay receipt')
    route = route_record(c['mode'],c['slot'],row['x_um'],result)
    step,m = row['step'],row['motion']
    need(enc(route)==enc(row['route']) and route['written']==m['commands']==step['sent'] and
         set(step)=={'sent','prefix','states90','state91'} and all(valid(v) for v in step.values()),
         'wrong observation, proposal, step or dose')
    start = source()[c['index']]['screens'][c['role']]['start']
    record = dict(key=c['key'],motion=m,wall_ns=row['wall_ns'],replay_ns=row['replay_ns'],replayed=pin(m))
    return env.old.audit.recount_arm(record,c['key'],start,'move-a' if c['role']==0 else 'move-b')[c['role']]


def paired(rows):
    need(len(rows)==4 and len({r['x_um'] for r in rows})==len({r['motion']['start'] for r in rows})==1
         and len({r['motion']['commands'] for r in rows})==4,'mismatched start or duplicate applied commands')
    differences = []
    for base,damped in zip(rows[:2],rows[2:],strict=True):
        need(base['route']['proposal']==damped['route']['proposal'] and
             all(base['step'][k]==damped['step'][k] for k in ('prefix','states90')) and
             base['motion']['signals'][:90]==damped['motion']['signals'][:90], 'pre-dose drift')
        differences.append(base['step']['state91']!=damped['step']['state91'])
    return differences


def recount(p,phase,rows):
    result = fit()
    keys = cells(p,phase)
    need(type(rows) is list and len(rows)==len(keys)==len(PHASES[phase])*8,'partial panel')
    decisions = [score(row,c,result) for row,c in zip(rows,keys,strict=True)]
    changed = sum(sum(paired(rows[k:k+4])) for k in range(0,len(rows),4))
    for k in range(0,len(rows),8):
        need(len({r['x_um'] for r in rows[k:k+8]})==1 and
             len({r['motion']['commands'] for r in rows[k:k+8]})==8,'role-dependent sensor or duplicate commands')
    return dict(plan=pin(p),phase=phase,records=pin(rows),decisions=pin(decisions),episodes=len(rows),
                prefix_pairs=len(rows)//2,first_state_differences=changed,
                changed_steps=sum(len(r['route']['changed']) for r in rows),
                strict={mode:sum(d['strict'] for d in decisions[k::4]) for k,mode in enumerate(MODES)})


def verify(p,phase):
    doc = read(HERE/(phase+'.json.gz'))
    need(set(doc)=={'records','summary'} and enc(recount(p,phase,doc['records']))==enc(doc['summary']),
         'summary mismatch')
    return doc


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--freeze',type=Path)
    mode.add_argument('--release',choices=PHASES)
    mode.add_argument('--verify',choices=PHASES)
    opt = cli.parse_args()
    if opt.freeze:
        bank(opt.freeze.resolve(),fit())
        save(HERE/'plan.json',plan())
    p = lock()
    print('plan',pin(p))
    if opt.release:
        need(not (HERE/(opt.release+'.json.gz')).exists() and not (HERE/'tail.json.gz').exists(),'closed')
        order = permit(p,opt.release)
        save(HERE/'release.json',order)
        print('permit',pin(order),len(order['keys']))
    if opt.verify:
        doc = verify(p,opt.verify)
        print(pin(doc),doc['summary'])
