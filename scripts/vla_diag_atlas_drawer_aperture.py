"""New Atlas quantitative drawer requests. No task bank, registry, or state database."""
from itertools import product
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from vla_diag_atlas import ARENAS, canonical, sha
from vla_diag_atlas_slide import need

VERSION = 'atlas-drawer-aperture-v1'
STARTS = tuple(product(('main','kitchen','living','study'),('wooden_cabinet','white_cabinet')))
GOALS = (50_000,100_000)
LEVELS = ('top','middle','bottom')
TICKS = 280
WALL = 120_000_000_000


def generate(index,choice):
    need(type(index) is int and 0<=index<len(STARTS) and type(choice) is int and choice in (0,1),'bad request')
    surface,cabinet = STARTS[index]
    stem,table,kind,_ = ARENAS[surface]
    side = 1 if (index//2+index%2)%2==0 else -1
    yaw = '0.000000000000' if side>0 else '3.141592653590'
    name = cabinet+'_1'
    def box(x,y,h):
        return ' '.join(f'{v/1000:.3f}' for v in (x-h,y-h,x+h,y+h))
    cab = box(35,side*195,2)
    other = box(-125,-side*185,31 if surface=='main' else 2)
    levels = [f'{name}_{level}_region' for level in LEVELS]
    guards = [['close',k] for k in levels[1:]]
    conditions = ' '.join('('+' '.join(a)+')' for a in guards)
    cm = ('five','ten')[choice]
    text = (f'push the top drawer inward until it is {cm} centimeters open then withdraw the hand '
            'and leave the other drawers and the butter still')
    prefix = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)', '  (:regions',
        f'    (cab_slot (:target {table}) (:ranges (({cab}))) (:yaw_rotation (({yaw} {yaw}))))',
        f'    (butter_slot (:target {table}) (:ranges (({other}))))',
        *(f'    ({l}_region (:target {name}))' for l in LEVELS), '  )',
        f'  (:fixtures {table} - {kind} {name} - {cabinet})', '  (:objects butter_1 - butter)',
        f'  (:init (on {name} {table}_cab_slot) (on butter_1 {table}_butter_slot) (open {levels[0]}) {conditions})'])
    # The native predicate only guards unrequested drawers. It is already true at reset.
    bddl = f'{prefix}\n  (:language {text})\n  (:obj_of_interest {name})\n  (:goal (And {conditions}))\n)\n'
    job = dict(version=VERSION,index=index,choice=choice,cabinet=cabinet,surface=surface,side=side,
               instruction=text,seed=434000+index,goal_um=GOALS[choice],guards=guards,reset=sha(prefix),
               bddl=sha(bddl),semantic=['retain_aperture','top',GOALS[choice]],ticks=TICKS,hz=20)
    job['request'] = sha(canonical(job))
    return job,bddl


def score(start,choice,rows):
    """Per tick: 3 joint positions (µm), bystander displacement (µm) and rotation (mdeg),
    robot contact mask (top/middle/bottom/case/butter), original support, native guard.
    """
    need(type(choice) is int and choice in (0,1) and type(rows) is list and len(rows)==TICKS,'wrong horizon')
    need(type(start) is list and len(start)==3 and all(type(q) is int for q in start) and
         -160000<=start[0]<-140000 and all(0<q<=10000 for q in start[1:]),'bad handover')
    target = GOALS[choice]
    first = hit = withdrawn = None
    streak = advance = other = run = 0
    previous = start[0]
    safe = True
    for i,r in enumerate(rows,1):
        need(type(r) is list and len(r)==8 and all(type(x) is int for x in r) and
             all(-200000<=x<=40000 for x in r[:3]) and r[3]>=0 and 0<=r[4]<=180000 and
             0<=r[5]<32 and r[6] in (0,1) and r[7] in (0,1),'bad physical signal')
        if r[5]&1:
            first = first or i
            advance += r[0]-previous
        previous = r[0]
        other += bool(r[5]&30)
        safe = safe and all(abs(r[j]-start[j])<=5000 for j in (1,2)) and max(r[3:5])<=5000 and r[6]==1
        aligned = abs(-r[0]-target)<=12000
        if aligned:
            hit = hit or i
        streak = streak+1 if aligned else 0
        run = run+1 if aligned and not r[5] else 0
        if run>=20:
            withdrawn = withdrawn or i
    enough = first is not None and advance>=20000
    good = run>=20 and safe and enough
    return dict(strict=good and other==0,low_impact=good and other<=2,first_touch=first,first_hit=hit,
                first_clear20=withdrawn,hit_then_left=hit is not None and any(abs(-r[0]-target)>12000 for r in rows[hit:]),
                end_hit=streak>0,held20=streak>=20,clear20=not any(r[5] for r in rows[-20:]),
                final_error_um=-previous-target,progress_um=advance,push=enough,other_ticks=other,
                movement_safe=safe,native_guard20=all(r[7] for r in rows[-20:]))
