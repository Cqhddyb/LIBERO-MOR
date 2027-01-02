"""Relative drawer excursion: the peak, dwell and return must all occur in one trace."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from vla_diag_atlas_drawer_aperture import ARENAS, LEVELS, TICKS, WALL, STARTS, sha, canonical, need

VERSION = 'atlas-drawer-excursion-v1'
DEPTHS = (40_000,80_000)
TOL = 12_000
WINDOW = 20


def generate(index,choice):
    need(type(index) is int and 0<=index<len(STARTS) and type(choice) is int and choice in (0,1),'bad request')
    surface,cabinet = STARTS[index]
    stem,table,kind,_ = ARENAS[surface]
    side = (-1)**(index//2+index%2)
    yaw = '0.000000000000' if side==1 else '3.141592653590'
    name = cabinet+'_1'
    def box(x,y,h):
        return ' '.join(f'{v/1000:.3f}' for v in (x-h,y-h,x+h,y+h))
    cab = box(15,side*213,2)
    other = box(-105,-side*160,31 if surface=='main' else 2)
    levels = [f'{name}_{level}_region' for level in LEVELS]
    guards = [['close',k] for k in levels[1:]]
    conditions = ' '.join('('+' '.join(a)+')' for a in guards)
    cm = ('four','eight')[choice]
    text = (f'push the top drawer in by {cm} centimeters and hold it there for one second then return it '
            'to its starting position and withdraw the hand while leaving the butter and other drawers still')
    prefix = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)', '  (:regions',
        f'    (cab_slot (:target {table}) (:ranges (({cab}))) (:yaw_rotation (({yaw} {yaw}))))',
        f'    (butter_slot (:target {table}) (:ranges (({other}))))',
        *(f'    ({l}_region (:target {name}))' for l in LEVELS), '  )',
        f'  (:fixtures {table} - {kind} {name} - {cabinet})', '  (:objects butter_1 - butter)',
        f'  (:init (on {name} {table}_cab_slot) (on butter_1 {table}_butter_slot) (open {levels[0]}) {conditions})'])
    bddl = f'{prefix}\n  (:language {text})\n  (:obj_of_interest {name})\n  (:goal (And {conditions}))\n)\n'
    job = dict(version=VERSION,index=index,choice=choice,cabinet=cabinet,surface=surface,side=side,
               instruction=text,seed=498000+index,goal_um=DEPTHS[choice],guards=guards,reset=sha(prefix),
               bddl=sha(bddl),semantic=['drawer_stroke_and_return','top',DEPTHS[choice]],ticks=TICKS,hz=20)
    job['request'] = sha(canonical(job))
    return job,bddl


def score(start,choice,rows):
    """Quantized evaluator signals, not policy inputs. All reported ticks are one-based."""
    need(type(choice) is int and choice in (0,1) and type(rows) is list and len(rows)==TICKS,'wrong horizon')
    need(type(start) is list and len(start)==3 and all(type(x) is int for x in start) and
         -160000<=start[0]<-140000 and all(0<x<=10000 for x in start[1:]),'invalid initial slides')
    goal = DEPTHS[choice]
    entered = dwell = restored = None
    run = clear = inward = outward = longest = other = prev = peak = 0
    safe, lost = True, False
    for t,r in enumerate(rows,1):
        need(type(r) is list and len(r)==8 and all(type(v) is int for v in r) and
             all(-200000<=x<=40000 for x in r[:3]) and r[3]>=0 and 0<=r[4]<=180000 and
             0<=r[5]<32 and r[6] in (0,1) and r[7] in (0,1),'bad physical signal')
        travel = r[0]-start[0]
        peak = max(peak,travel)
        if r[5]&1:
            if dwell is None:
                inward += travel-prev
            else:
                outward += prev-travel
        prev = travel
        other += bool(r[5]&30)
        safe = safe and max(abs(r[j]-start[j]) for j in (1,2))<=5000 and max(r[3:5])<=5000 and r[6:]==[1,1]
        if abs(travel-goal)<=TOL:
            entered = entered or t
            run += 1
            longest = max(run,longest)
            if run>=WINDOW:
                dwell = dwell or t
        else:
            run = 0
        back = abs(travel)<=TOL and not r[5]
        clear = clear+1 if back else 0
        if dwell and clear>=WINDOW:
            restored = restored or t
        if restored and not back:
            lost = True
    valid_peak = abs(peak-goal)<=TOL
    witnessed = min(inward,outward)>=goal-TOL
    terminal = clear>=WINDOW
    good = valid_peak and restored is not None and terminal and safe and witnessed
    return dict(strict=good and other==0,low_impact=good and other<=2,first_hit=entered,
                first_dwell=dwell,longest_dwell=longest,first_restore20=restored,restore_lost=lost,
                peak_um=peak,peak_ok=valid_peak,final_error_um=prev,contact_in_um=inward,contact_out_um=outward,
                contact_both=witnessed,returned20=terminal,other_ticks=other,movement_safe=safe,
                native_guard20=all(r[7] for r in rows[-WINDOW:]))
