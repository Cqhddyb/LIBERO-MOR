"""Optional, evaluator-only decomposition of existing native strict criteria. Not another judge."""
from collections import Counter
from itertools import groupby
from vla_diag_pair_host import need

LABELS = dict(
    depth20='末窗相对进深对齐',position20='末窗初始参照进深和横向位置',
    support20='末窗三物持续原支撑',clear20='末窗无机器人接触',push='各要求物接触净推进达标',
    safe_motion='高度、倾斜和保护物漂移合规',no_other='全程无旁物接触',
    order='两步按序完成',preserved='第一项完成后未破坏',
    count='接触段数符合指令',pad3='每个已发生的接触段均有连续三拍指端接触',
    stable='全程位移和转动合规',supported='全程三物持续原支撑',separate='全程无物间接触',
    high20='末窗手端净空达标')


def contacts(z,side,g):
    need(type(side) is int and side in range(4) and len(z)==280,'incomplete touch sequence')
    obj = side//2
    events = []
    for t in [i for i,r in enumerate(z) if r[12] & (1<<obj)]:
        if not events or t-events[-1][-1]-1>=20:
            events.append([])
        events[-1].append(t)
    longest = []
    for event in events:
        active = [bool(r[13] & (3<<(2*obj))) for r in z[event[0]:event[-1]+1]]
        longest.append(max((len(list(section)) for yes,section in groupby(active) if yes),default=0))
    need([(x[0]+1,x[-1]+1,k) for x,k in zip(events,longest,strict=True)]==
         [(r['begin'],r['end'],r['longest']) for r in g['contacts']],'contact boundaries disagree')
    tail = z[-20:]
    f = dict(count=len(events)==1+side%2, pad3=min(longest)>=3 if longest else None,
             stable=all(r[i+3]<=5000 and sum(x*x for x in r[i:i+3])<=5000**2 for i in (0,4,8) for r in z),
             supported=all(r[14]==7 for r in z),separate=not any(r[16] for r in z),
             no_other=not any(r[12] & (7^(1<<obj)) for r in z),clear20=not any(r[12] for r in tail),
             high20=min(r[17] for r in tail)>=50000)
    need((f['count'] and f['pad3'])==g['dwell'] and (f['clear20'] and f['high20'])==g['withdrawn20'] and
         all(f[k] for k in ('stable','supported','separate','no_other'))==g['safe'] and
         f['supported']==(g['unsupported_ticks']==0) and f['no_other']==(g['other_ticks']==0) and
         f['separate']==(g['inter_ticks']==0) and g['nominal20']==all(r[15]==7 for r in tail),
         'contact judge disagreement')
    return f


def alignment(z,side,g,axis,reset):
    order = axis=='order'
    need(type(side) is int and side in (0,1) and len(z)==(560 if order else 280),'wrong alignment horizon')
    # (index of mover, index of reference, signed x_ref(0)-x_mover(0)), physical order throughout.
    if axis=='mover':
        roles = [(side,1-side,reset['gap_um']*(1-2*side))]
    elif axis=='reference':
        roles = [(2,side,-reset['gaps_um'][side])]
    else:
        need(order,'unsupported task axis')
        roles = [(i,2,reset['gaps_um'][i]) for i in (0,1)]
    tail = z[-20:]
    moving = {i for i,_,_ in roles}
    fixed = set(range(3))-moving
    net = []
    for i,_,delta in roles:
        progress = sum(r[4*i]-(z[t-1][4*i] if t else 0) for t,r in enumerate(z) if r[12]&(1<<i))
        net.append(progress if delta>0 else -progress)
    f = dict(depth20=all(abs(r[4*i]-r[4*j]-d)<=20000 for r in tail for i,j,d in roles),
             position20=all(abs(r[4*i]-d)<=20000 and abs(r[4*i+1])<=20000 for r in tail for i,_,d in roles),
             support20=all(r[14]==7 for r in tail),clear20=not any(r[12] for r in tail),push=min(net)>=1000,
             safe_motion=all(max(r[3:12:4])<=10000 and all(abs(r[4*i+2])<=5000 for i in moving) and
                 all(sum(x*x for x in r[4*i:4*i+3])<=10000**2 for i in fixed) for r in z),
             no_other=not any(r[12]&(1<<i) for r in z for i in fixed))
    need(f['depth20']==g['relation20'] and f['safe_motion']==g['safe'] and
         all(f[k] for k in ('depth20','position20','support20','clear20'))==g['released20'] and
         f['no_other']==(g['reference_ticks' if order else 'other_ticks']==0) and
         net==([e['signed_push_um'] for e in g['events']] if order else [g['contact_progress_um']]),
         'relative pose, contact or physical safety disagrees')
    if order:
        # Retain the native temporal witnesses. No hypothetical first-task retention if it never settled.
        a,b = g['events'][side],g['events'][1-side]
        ready = a['first_released20']
        begin = min((x for x in (b['first_touch'],b['first_move']) if x is not None),default=None)
        f['order'] = ready is not None and begin is not None and ready<begin and b['first_released20'] is not None
        f['preserved'] = a['first_breach'] is None if ready is not None else None
        need(g['first']==side and ready==g['first_ready'] and begin==g['second_start'] and
             f['order']==g['ordered'] and (f['preserved'] is False)==g['lost_first'],'order disagreement')
    return f


def criteria(item,reset,record,grade):
    axis = item['axis']
    need(item['request']==record['binding']['request'],'incorrect criterion request')
    args = record['signals'],item['side'],grade
    flags = contacts(*args) if axis=='count' else alignment(*args,axis,reset)
    need(all(k in LABELS and (type(v) is bool or v is None) for k,v in flags.items()) and
         all(v is not False for v in flags.values())==grade['strict'],'criteria disagree with strict')
    return flags


def failures(flags):
    return sorted(k for k,v in flags.items() if v is False)


def summarize(rows):
    out = {}
    for axis in sorted({r['axis'] for r in rows}):
        part = [r for r in rows if r['axis']==axis]
        flags = [r['criteria'] for r in part]
        need(all(set(f)==set(flags[0]) and r['strict']==(not failures(f)) for f,r in zip(flags,part,strict=True)),
             'incomplete criterion breakdown')
        by = {k:dict(failed=sum(f[k] is False for f in flags),applicable=sum(f[k] is not None for f in flags))
              for k in sorted(flags[0])}
        out[axis] = dict(n=len(part),by_criterion=by,
                         patterns=dict(Counter('+'.join(failures(f)) or 'pass' for f in flags)))
    return out
