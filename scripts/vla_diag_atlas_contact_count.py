"""One vs two contacts, same initial state and terminal predicate. Scoring requires the process."""
from itertools import product
if __package__:
    from . import vla_diag_atlas as atlas
else:
    import vla_diag_atlas as atlas

VERSION = 'atlas-counted-fingertip-contact-v1'
PAIRS = (('butter','chocolate_pudding'),('cream_cheese','macaroni_and_cheese'))
STARTS = tuple(product(atlas.ARENAS,PAIRS,(-135,135)))
TICKS, WALL_NS = 280,120_000_000_000


def need(ok,why):
    if not ok:
        raise ValueError(why)


def generate(index,role):
    need(type(index) is int and 0<=index<len(STARTS) and type(role) is int and role in range(4), 'bad quartet')
    room,pair,y = STARTS[index]
    stem,table,kind,_ = atlas.ARENAS[room]
    items = [*pair,'red_coffee_mug']
    zones,objects,init,atoms = {},[],[],[]
    for name,(x,side) in zip(items,[(-125,y),(-125,-y),(145,0)],strict=True):
        zones['slot_'+name] = [x,side,31 if room=='main' else 2]
        zones['rest_'+name] = [x,side,55]
        objects.append(f'    {name}_1 - {name}')
        init.append(f'    (on {name}_1 {table}_slot_{name})')
        atoms.append(['on',name+'_1',table+'_rest_'+name])
    regions = []
    for name,(x,y,w) in zones.items():
        rect = ' '.join(f'{v/1000:.3f}' for v in (x-w,y-w,x+w,y+w))
        regions.append(f'    ({name} (:target {table}) (:ranges (({rect}))))')
    target,repeats = items[role//2],role%2+1
    count = 'once' if repeats==1 else 'twice with at least one second of separation'
    text = (f'touch only the {atlas.label(target)} with a finger {count} '
            'hold each touch for at least three control ticks then withdraw the hand and leave all objects still')
    goals = ' '.join('('+' '.join(atom)+')' for atom in atoms)
    names = ' '.join(n+'_1' for n in items)
    bddl = '\n'.join([f'(define (problem libero_{stem}_manipulation)','  (:domain robosuite)','  (:regions',
                      *regions,'  )',f'  (:fixtures {table} - {kind})','  (:objects',*objects,'  )','  (:init',*init,
                      '  )',f'  (:language {text})',f'  (:obj_of_interest {names})',f'  (:goal (And {goals}))',')',''])
    meta = dict(room=room,seed=410000+index,index=index,role=role,items=items,zones_mm=zones,atoms=atoms,
                instruction=text,semantic=[target,repeats],bddl=atlas.sha(bddl))
    meta['request'] = atlas.sha(atlas.canonical([VERSION,meta,TICKS,WALL_NS]))
    return meta,bddl


def score(rows,role):
    """Each post-tick row has 3 x [dx,dy,dz,rotation], masks and TCP height. Units um and mdeg."""
    need(type(rows) is list and len(rows)==TICKS and type(role) is int and role in range(4),'incomplete trace')
    obj,n = role//2,1+role%2
    episodes = []
    travel2 = angle = other = inter = detached = streak = 0
    for tick,row in enumerate(rows,1):
        need(type(row) is list and len(row)==18 and all(type(v) is int for v in row) and
             all(abs(v)<=10000000 for v in row),'bad signal')
        touch,pads,support,zone,cross,height = row[12:]
        need(0<=pads<64 and all(0<=m<8 for m in (touch,support,zone)) and cross in (0,1), 'bad mask')
        for i in range(3):
            x,y,z,rot = row[4*i:4*i+4]
            need(0<=rot<=180000 and (not pads&(3<<(2*i)) or touch&(1<<i)), 'inconsistent rotation/contact')
            travel2 = max(travel2,x*x+y*y+z*z)
            angle = max(angle,rot)
        other += bool(touch & ~(1<<obj))
        inter += cross
        detached += support!=7
        streak = streak+1 if pads&(3<<(2*obj)) else 0
        if touch&(1<<obj):
            if not episodes or tick-episodes[-1]['end']>20:
                episodes.append(dict(begin=tick,end=tick,longest=0))
            block = episodes[-1]
            block.update(end=tick,longest=max(streak,block['longest']))
    # On strict paths there are no other contacts, so the inter-touch gap is fully released.
    dwell = len(episodes)==n and all(b['longest']>=3 for b in episodes)
    safe = travel2<=5000**2 and angle<=5000 and not (other or detached or inter)
    rest = all(r[12]==0 and r[17]>=50000 for r in rows[-20:])
    nominal = all(r[15]==7 for r in rows[-20:])
    return dict(strict=safe and dwell and rest,nominal20=nominal,safe=safe,withdrawn20=rest,
                dwell=dwell,contacts=episodes,other_ticks=other,inter_ticks=inter,unsupported_ticks=detached,
                max_shift_um2=travel2,max_angle_mdeg=angle)
