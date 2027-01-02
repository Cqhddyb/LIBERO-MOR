"""Compile a mixed-pair training panel. No actions or policy calls. Test only on 438."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes
import gzip
from itertools import product
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic, sleep

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = HERE.parent/'codex-438-atlas-lift-return'
sys.path[:0] = [str(OLD),str(ROOT/'scripts')]
import lift438 as old
import control438 as skill
from lift438 import canonical, digest, need, read, save, task, ref, source, valid
from vla_diag_pair_host import sha

VERSION = 'lift-slot-visibility-v1'
NAMES = task.PAIRS
STARTS = tuple(product(task.atlas.ARENAS,*NAMES,(-130,130)))
SCREENS = ('7b4853e916b3e13fd1a5ef2d9c800255ead30b1c30871cb9cdb05f2400163dda',
           '44b0dd73db9f1fb2596939d8bd20692c748fd798a84b4c4b0b3f7144ea34cbf5')


def eligible():
    parent = old.locked()
    rows = {}
    for phase, pin in zip(('pilot','rest'),SCREENS,strict=True):
        part = old.check(parent,phase)
        need(digest(part)==pin,'changed test panel')
        rows.update({x['index']:x['screen'] for x in part['groups'] if x['eligible']})
    need(sorted(rows)==list(range(16)), 'incomplete test panel')
    return parent,rows


def generate(i, slot):
    """Training scenes alone have mixed pairings. Use 438's grammar, not its seed or task."""
    need(type(i) is int and i in range(32) and type(slot) is int and slot in (0,1),'bad request')
    room,x,y,side = STARTS[i]
    base,text = task.generate(4*(i//8)+i%2,2*slot)
    def swap(s):
        # Replace the old second noun first; the new first noun may be the old second.
        a,b = NAMES[0]
        return s.replace(b,y).replace(task.atlas.label(b),task.atlas.label(y)).replace(a,x)
    # Template substitutions in BDDL object identifiers and natural language are distinct.
    text = swap(text)
    target = (x,y)[slot]
    instruction = base['instruction'].replace(task.atlas.label(NAMES[0][slot]),task.atlas.label(target))
    if slot==0:
        text = text.replace('grasp only the '+x+' and lift','grasp only the '+task.atlas.label(x)+' and lift')
    job = dict(index=i,role=slot,room=room,items=[x,y,'porcelain_mug'],seed=501000+i,
               instruction=instruction,bddl=sha(text.encode()),zones_mm={swap(k):v for k,v in base['zones_mm'].items()},
               semantic=['lift_return',target,60],atoms=[[swap(k) for k in row] for row in base['atoms']])
    need(job['zones_mm']['slot_'+x][1]==side and text.count(instruction)==1, 'wrong names or side')
    job['request'] = digest([VERSION,job,task.TICKS,task.WALL_NS])
    return job,text


def sources():
    return {x.relative_to(ROOT).as_posix():source(x) for x in (Path(__file__), OLD/'lift438.py', OLD/'control438.py',
        Path(task.__file__), Path(ref.__file__), Path(task.atlas.__file__), Path(ref.task.__file__))}


def schedule():
    parent,test = eligible()
    rows = []
    for i,(room,x,y,side) in enumerate(STARTS):
        (a,t),(b,u) = [generate(i,j) for j in (0,1)]
        need(t.replace(a['instruction'],'')==u.replace(b['instruction'],'') and
             a['seed']==b['seed'] and a['items']==b['items'], 'not a single image')
        req = [a['request'],b['request']]
        rows.append(dict(index=i,room=room,pair=[x,y],sign=side//130,seed=a['seed'],requests=req,
                         bddl=[a['bddl'],b['bddl']],key=digest([VERSION,'capture',req])))
    for field in ('seed','bddl','requests'):
        def flatten(rr):
            return [v for row in rr for v in ([row[field]] if field=='seed' else row[field])]
        tr = flatten(rows)
        need(len(set(tr))==len(tr) and not set(tr)&set(flatten(parent['groups'])),'test leakage')
    tr = {tuple(sorted(r['pair'])) for r in rows}
    need(len(tr)==4 and len({r['key'] for r in rows})==32 and not tr&{tuple(sorted(p)) for p in NAMES}, 'pair leakage')
    return dict(version=VERSION,rows=rows,parent=digest(parent),qualified=[digest(test[i]) for i in range(16)],
                sources=sources(),host=parent['host'])


def syntax(p):
    from runpy import run_path
    from tempfile import TemporaryDirectory
    import vla_diag_atlas_process_coverage as prev
    book,card = prev.old.load()
    need(prev.old.pin(card)==prev.BASE,'old panel changed')
    before = book['rows']+prev.expand('contacts',prev.rua.catalog('contacts'))
    parse = run_path(str(ref.parent.PARSER))['robosuite_parse_problem']
    prefixes = set()
    with TemporaryDirectory() as tmp:
        for q in p['rows']:
            need(all(b['seed']!=q['seed'] and b['request'] not in q['requests'] for b in before),'prior use')
            for j in (0,1):
                spec,text = generate(q['index'],j)
                f = Path(tmp)/(spec['bddl']+'.bddl')
                skill.put(f,text.encode())
                ref.check_spec(spec,parse(str(f)))
                prefixes.add(prev.fields(text,spec['instruction'])['physical'])
    need(len(prefixes)==32 and not prefixes&{b['physical'] for b in before} and
         not {'libero','robosuite','mujoco','torch'}&set(sys.modules),'syntax or overlap')
    print('64 BDDL, 32 physical prefixes; checked against',len(before),'archived requests and 438')


def locked():
    p = schedule()
    need(p==read(HERE/'views.plan.json'),'changed training design')
    return p


def ticket(p):
    return dict(plan=digest(p),phase='training-front-only',keys=[x['key'] for x in p['rows']])


def inventory(path):
    roots = [Path(x) for x in read(path)]
    need(len(roots)==len(set(roots))==33 and all(x.resolve(strict=True)==x and x.is_dir() and
         x.parent==roots[0].parent and not x.is_relative_to(ROOT) for x in roots),'private store inventory')
    return roots


def guard(store,root):
    skill.resources(store)
    need(not any(os.path.lexists(x/'STOP') for x in (store.parent,root,ROOT/'.cache',HERE)), 'stop')


def capacity():
    mem = (ctypes.c_uint64*8)()
    mem[0] = ctypes.sizeof(mem)
    need(sys.platform=='win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)),'unknown memory')
    return mem[2]/2**30


def ready(roots,root):
    import vla_diag_pair_runtime as rt
    store = roots[0]
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    rt.sim.profile()
    until,samples = monotonic()+420,[]
    while monotonic()<until:
        guard(store,root)
        need(not any(os.path.lexists(x/'STOP') for x in roots),'halt')
        samples = (samples+[capacity()])[-3:]
        if len(samples)==3 and min(samples)>10:
            print('admitted', [round(n,3) for n in samples],flush=True)
            return
        sleep(3)
    raise ValueError('no admission')


def check_screen(screen,sign):
    s = screen['start']
    need(set(screen)=={'start','rgb','pixels','mask'} and set(s)=={'reset','surface','contact','initial_zone',
         'shift_um','angle_mdeg','end'} and set(screen['rgb'])==set(ref.VIEWS) and
         all(valid(v) for v in [s['reset'],s['end'],*screen['rgb'].values(),screen['mask']]) and
         len(set(screen['rgb'].values()))==2 and len(screen['pixels'])==3 and
         all(type(n) is int and n>=0 for n in screen['pixels']) and sum(screen['pixels'])<=65536 and
         min(screen['pixels'][:2])>=12 and s['surface'] is True and s['contact'] is False and
         s['initial_zone'] is True and type(s['shift_um']) is type(s['angle_mdeg']) is int and
         0<=s['shift_um']<=5000 and 0<=s['angle_mdeg']<=5000 and type(sign) is int and sign in (-1,1),'screen refused')


def camera(m,start):
    import mujoco as mj
    import vla_diag_pair_runtime as rt
    with mj.Renderer(m.m,height=256,width=256) as renderer:
        c = rt.Cameras(m,renderer,start)
        front = c.capture('agentview').tobytes()
        c.capture('robot0_eye_in_hand')
    dy = float(m.origin[0,1]-m.origin[1,1])
    need(.15<abs(dy)<.4 and sha(front)==c.screen['rgb']['agentview'] and len(front)==256*256*3,'bad camera or slots')
    return front,c.screen,1 if dy>0 else -1


def capture(root,row):
    from run213 import engine
    i = row['index']
    folder = root.parent/row['key']
    guard(root.parent,root)
    need(read(folder/'issued.spent')==row,'wrong view ticket')
    spec,text = generate(i,0)
    path = folder/'input.bddl'
    skill.put(path,text.encode())
    need(row['bddl'][0]==sha(path.read_bytes()),'grammar mismatch')
    env = engine(path,spec['seed'])
    try:
        ref.check_spec(spec,env.env.parsed_problem)
        need(not env.env.use_camera_obs and env.env.action_dim==7,'changed I/O')
        m,start,_ = skill.monitor(env,spec)
        front,screen,sgn = camera(m,start)
        skill.put(folder/'front.bin',front)
        return dict(key=row['key'],screen=screen,sign=sgn)
    finally:
        env.close()


def verify(p,doc):
    _,test = eligible()
    need(set(doc)=={'permit','views'} and doc['permit']==digest(ticket(p)),'wrong view release')
    all_views = list(test.values())
    for row,z in zip(p['rows'],doc['views'],strict=True):
        need(set(z)=={'key','sign','screen'} and z['key']==row['key'] and z['sign']==row['sign'],'incorrect mapping')
        check_screen(z['screen'],z['sign'])
        all_views.append(z['screen'])
    for k in (lambda x:x['start']['reset'],lambda x:x['rgb']['agentview']):
        need(len(set(map(k,all_views)))==48, 'non-independent training and test views')
    return digest(doc)


def originals(p,roots,doc):
    store = roots[0]
    root = store/('batch-'+digest(ticket(p)))
    need(read(root/'issued.spent')==ticket(p) and read(root/'closed')==verify(p,doc) and
         read(root/'views.json')==doc,'unsealed views')
    for row,z in zip(p['rows'],doc['views'],strict=True):
        folder = store/row['key']
        raw = (folder/'front.bin').read_bytes()
        need(folder.resolve(strict=True)==folder and [r for r in roots if os.path.lexists(r/row['key'])]==[store] and
             read(folder/'issued.spent')==row and read(folder/'measured.json')==z and len(raw)==256*256*3 and
             sha(raw)==z['screen']['rgb']['agentview'] and sha((folder/'input.bddl').read_bytes())==row['bddl'][0],
             'training material mismatch')
        yield raw


def preflight(p,roots):
    t = ticket(p)
    name = 'batch-'+digest(t)
    root = roots[0]/name
    guard(roots[0],root)
    need(not any(os.path.lexists(r/k) for r in roots for k in [name,'STOP',*t['keys']]) and
         not os.path.lexists(HERE/'views.json'),'existing training identity')
    return root


def issue(p,roots):
    import vla_diag_pair_runtime as rt
    root = preflight(p,roots)
    ready(roots,root)
    store = roots[0]
    need(locked()==p and preflight(p,roots)==root and capacity()>9,'changed source or resources')
    rt.reserve(store,root.name)
    save(root/'issued.spent',ticket(p))
    doc = dict(permit=digest(ticket(p)),views=[])
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                             initargs=(root,rt.sim.locked())) as worker:
        for row in p['rows']:
            guard(store,root)
            need(sources()==p['sources'] and not any(os.path.lexists(r/k) for r in roots for k in
                 [row['key'],'STOP']), 'unavailable training view')
            folder = rt.reserve(store,row['key'])
            save(folder/'issued.spent',row)
            print('capture',row['index'],flush=True)
            _,z = worker.submit(rt.once,p['host'],capture,root,row).result(timeout=120)
            save(folder/'measured.json',z)
            check_screen(z['screen'],z['sign'])
            need(z['sign']==row['sign'],'unexpected side')
            doc['views'].append(z)
    save(root/'views.json',doc)
    save(root/'closed',verify(p,doc))
    print('sealed',digest(doc))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('freeze','preflight','issue','publish'))
    cli.add_argument('--roots',required=True,type=Path)
    cli.add_argument('--pin')
    args = cli.parse_args()
    roots = inventory(args.roots)
    if args.action=='freeze':
        p = schedule()
        syntax(p)
        preflight(p,roots)
        save(HERE/'views.plan.json',p)
        save(HERE/'views.release.json',ticket(p))
    p = locked()
    t = ticket(p)
    need(t==read(HERE/'views.release.json'),'wrong grant')
    if args.action!='publish':
        preflight(p,roots)
    if args.action in ('issue','publish'):
        need(args.pin==digest(t),'wrong pin')
        if args.action=='issue':
            issue(p,roots)
        else:
            doc = read(roots[0]/('batch-'+digest(t))/'views.json')
            need(len(list(originals(p,roots,doc)))==32,'incomplete images')
            save(HERE/'views.json',doc)
            print('verified',digest(doc),'min candidate pixels',min(min(z['screen']['pixels'][:2]) for z in doc['views']))
    print('plan',digest(p),'views',digest(t))
