"""Check fixed RUA transfers against sealed physical records, not separate robot episodes."""
import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-446-atlas-native-lift'
MOTOR = HERE.parent/'codex-455-rua-fixed-motor-parity'
sys.path[:0] = [str(OLD),str(MOTOR),str(HERE.parents[2]/'scripts')]
import first446 as molmo
import tbd446 as tbd
import receipt455 as motor
import vla_diag_rua_recorded_motor as wire
from evidence446 import inspect, a, pilot, digest, need, read, save, source, canonical, sha

PRIOR = '16bbe70043c341847b18cee303e1d72d2bf27c4ccaf1898dba03396e1491a5d0'


def frozen():
    original = a.design()
    cat,plan = original
    need(digest(plan)==pilot.PIN,'wrong original panel')
    one = json.loads(gzip.decompress(molmo.FILE.read_bytes()))['verified']
    need(digest(one)==molmo.SEAL,'wrong single verified record')
    doc = a.opened('tbd','pilot')
    tbd.recount(original,doc)
    selected = [('molmo',pilot.remaining(plan,'molmo')[0],one)]
    selected.extend(('tbd',j,u) for j,u in zip(pilot.remaining(plan,'tbd'),doc['units'],strict=True))
    need([(m,j['role']) for m,j,u in selected]==[('molmo',1)]+[('tbd',i) for i in range(4)],'panel mismatch')
    return cat['starts'][0],[(m,j,plan['profiles'][m]['horizon'],u) for m,j,u in selected]


def design():
    original = a.design()
    s = original[0]['starts'][0]
    commissioned = motor.design()
    need(motor.audit(read(MOTOR/'oft.json'),commissioned)==motor.SEAL and digest(original[1])==pilot.PIN,
         'missing commissioning or reference')
    actor = commissioned['profile']['actor']
    jobs = [dict(j,key=digest([a.task.VERSION,actor,j['request']])) for j in pilot.remaining(original[1],'tbd')]
    need(len({j['key'] for j in jobs})==4 and s['id']=='438-00' and
         not {j['key'] for j in jobs}&{j['key'] for g in original[1]['jobs'].values() for j in g},'wrong job keys')
    return s,dict(version=wire.VERSION,actor=actor,horizon=8,source=pilot.PIN,commission=motor.SEAL,
                  host=original[1]['host'],ticks=a.task.TICKS,wall_ns=a.task.WALL_NS,hz=20,stride=a.run.STRIDE,
                  jobs=jobs,reset_per_episode=True,warmup=0,physical_replay='alternate',rest_allowed=False,
                  inputs=commissioned['sources'] | original[1]['sources'] |
                  {p.relative_to(a.ROOT).as_posix():source(p) for p in [Path(wire.__file__),Path(__file__).resolve(),
                    OLD/'evidence446.py',OLD/'suffix446.py',OLD/'pilot446.py',OLD/'execute446.py',MOTOR/'receipt455.py']})


def fresh(store,plan):
    need(store.is_absolute() and store.resolve(strict=True)==store and not store.is_relative_to(a.ROOT)
         and store.is_dir() and not os.path.lexists(store/'STOP'),'original permanent store required')
    need(not any(os.path.lexists(store/k) for k in ['batch-'+digest(plan),*[j['key'] for j in plan['jobs']]]),
         'reserved or attempted; do not issue')


def check_one(m,j,h,u,entry):
    stats = u['stats']
    a.clocks(stats,h)
    need(j['key']==u['motion']['key'] and stats['commands']==u['motion']['commands'] and
         u['replay']['replayed']==digest(u['motion']) and u['replay']['attested']==digest([digest(u['motion']),u['commitments']])
         and digest(u['commitments'])==u['blocks'],'not a physical witness')
    transport = entry['transport']
    need(set(transport)=={'version','typed_sequence','routes'} and transport['version']==wire.VERSION and
         a.valid(transport['typed_sequence']) and set(transport['routes'])==set(wire.fixed.ROUTES),'wrong replay')
    need(canonical(entry)==canonical(dict(model=m,role=j['role'],witness=digest(u),transport=transport)),
         'wrong observation source')
    n = len(stats['queries'])
    grip = transport['routes']['direct']['continuous_grip_ticks']
    need(type(grip) is int and 0<=grip<=280,'bad grip count')
    for name,route in transport['routes'].items():
        # Only the schedule is reconstructible here; data commitments come from the physical witness.
        sched = wire.fixed.expected(h,name,bytes(n*h*28))
        sched.update(proposed=stats['proposed'],applied=stats['commands'],continuous_grip_ticks=grip)
        need(canonical(route)==canonical(sched),'schedule, source commands or complete proposals differ')
    alt = transport['routes']['alternate']
    return dict(episodes=1,native_blocks=n,proposed=n*h,applied=280,discarded=stats['discarded'],
                intermediate_grip=grip,alternate_returns=alt['returns'],takeovers=alt['next_direct'],
                alternate_end=alt['terminal_returns'],alternate_hits=alt['camera']['hits'],
                reads_per_route=alt['camera']['captures'],matched_routes=3)


def recount(rows,data):
    out = {}
    for (m,j,h,u),entry in zip(rows,data,strict=True):
        out.setdefault(m,Counter()).update(check_one(m,j,h,u,entry))
    return {m:dict(c) for m,c in out.items()}


def transfer(folder,s,m,j,h,measured):
    text = a.task.generate(s['index'],j['role'])[0]['instruction']
    controls = (folder/'applied.bin').read_bytes()
    tx,tape = wire.replay(folder,text,s['screen'],h,measured['stats'],controls)
    need(sha(tape)==measured['motion']['commands'] and len(tape)==7840,'wrong output')
    return tx,tape


def private(store,s,rows):
    need(store.resolve(strict=True)==store and not store.is_relative_to(a.ROOT) and store.is_dir(),'private root')
    result = []
    for m,j,h,u in rows:
        folder = store/j['key']
        need(folder.resolve(strict=True)==folder and canonical(inspect(folder,s,j,h))==canonical(u),'changed private episode')
        tx,_ = transfer(folder,s,m,j,h,u)
        item = dict(model=m,role=j['role'],witness=digest(u),transport=tx)
        check_one(m,j,h,u,item)
        result.append(item)
    need(not {'torch','mujoco','robosuite','libero'} & set(sys.modules),'unexpected execution')
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--store',type=Path,help='Optional trusted organizer receipts; reads five specific complete units only')
    args = cli.parse_args()
    s,rows = frozen()
    prior = read(HERE/'recorded.json')
    need(digest(prior)==PRIOR,'changed prior receipt')
    if args.store:
        need(canonical(private(args.store,s,rows))==canonical(prior),'private reconstruction differs')
    _,plan = design()
    need(canonical(plan)==canonical(read(HERE/'plan.json')),'OFT design drift')
    print(canonical(recount(rows,prior)))
    print('OFT plan',digest(plan),'| prior route receipts',PRIOR,'| no inference or new physics')
