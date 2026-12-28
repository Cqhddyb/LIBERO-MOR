"""An independent Atlas scene bank. No cabinet, core files, policy or simulator required to compile."""
from itertools import product
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-143-atlas-fixture-quartets'))
import gate143 as g
from gate143 import art, need, read, save, encode, sha
import vla_diag_atlas_cycle as judge

ARMS = ('passive', 'once', 'cycle')
ROOMS = ('main','kitchen','study')
STARTS = tuple(product(('white_yellow_mug','butter'), (0,1), ('0','1'), ROOMS))
WALL_NS = 180_000_000_000


def compile_task(i):
    need(type(i) is int and 0<=i<len(STARTS), 'unknown cycle')
    other, layout, initial, room = STARTS[i]
    return compile_scene(i,other,layout,initial,room,208000+i//3,judge.VERSION,0)


def compile_scene(i,other,layout,initial,room,seed,schema,shift_mm):
    """Compiler shared by independently registered rosters. Shift the fixture, never the loose object."""
    stem,table,kind,_ = art.ARENAS[room]
    end = 'on' if initial=='1' else 'off'
    actions = ['off' if end=='on' else 'on', end]
    prompt = ' then '.join(map(art.words,actions))
    regions, placements = [], []
    for name,(x,y) in zip(('flat_stove',other),art.LAYOUTS[layout][1:],strict=True):
        if name=='flat_stove':
            x += shift_mm
        h = 31 if room=='main' and name==other else 2
        rect = ' '.join(f'{v/1000:.3f}' for v in (x-h,y-h,x+h,y+h))
        regions.append(f'    (slot_{name} (:target {table}) (:ranges (({rect}))))')
        placements.append(f'    (on {name}_1 {table}_slot_{name})')
    predicate = f'(turn{end} flat_stove_1)'
    text = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)',
                      '  (:regions', *regions, '  )', f'  (:fixtures {table} - {kind} flat_stove_1 - flat_stove)',
                      f'  (:objects {other}_1 - {other})', '  (:init', *placements, f'    {predicate})',
                      f'  (:language {prompt})', '  (:obj_of_interest flat_stove_1)',
                      f'  (:goal (And {predicate}))', ')', ''])
    row = dict(index=i, graph=f'{room}--flat_stove--{other}', room=room, other=other, layout=layout,
               initial=initial, actions=actions, instruction=prompt, seed=seed, bddl=sha(text.encode()))
    row['keys'] = {k:sha(encode([schema,row,k])) for k in ARMS}
    return row,text


def schedule():
    jobs = [compile_task(i)[0] for i in range(len(STARTS))]
    need(len(jobs)==len({r['bddl'] for r in jobs})==24 and len({r['graph'] for r in jobs})==6 and
         len({k for r in jobs for k in r['keys'].values()})==72,'duplicate cycle')
    return dict(schema=judge.VERSION, jobs=jobs, extra_assets=g.EXTRA, hz=20, neutral=30, horizon=judge.HORIZON,
                handback=judge.HALF, wall_ns=WALL_NS, pilot=[0,1,2])


def locked():
    doc = read(HERE/'plan.json')
    need(encode(doc)==encode(schedule()), 'cycle plan changed')
    return doc,sha(encode(doc))


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    elif len(sys.argv)==3 and sys.argv[1]=='--export':
        doc,_ = locked()
        root = Path(sys.argv[2])
        root.mkdir(parents=True)
        for job in doc['jobs']:
            p = root/str(job['index'])
            p.mkdir()
            save(p/'request.json',job)
            (p/'task.bddl').write_bytes(compile_task(job['index'])[1].encode())
    else:
        need(len(sys.argv)==1,'unexpected arguments')
    print(locked()[1])
