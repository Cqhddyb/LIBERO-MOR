"""Split-goal process card. Give all arms the same 840 post-step samples, never copied endpoints."""
from collections import Counter,defaultdict

if __package__:
    from . import vla_diag_rua_split_repair as base
else:
    import vla_diag_rua_split_repair as base

need = base.need
ARMS = base.ARMS
STATES = ('ready','wrong_bin','unconfirmed','ambiguous')


def adjudicate(goal,objects,arm,streams,events,modes):
    """One user goal on one recorded branch. Motion events are supplied by the trusted host, not the policy."""
    need(arm in ARMS and len(events)==len(modes)==3 and modes[0]=='prefix' and
         modes[1] in (('move','unsupported') if arm in ARMS[2:] else ('idle',)) and
         modes[2] in ('move','unsupported'),'inconsistent mode')
    f = base.rescore(goal,streams,objects)
    for i,(name,event) in enumerate(zip((objects[0],objects[0],objects[1]),events,strict=True)):
        seq = streams['fingers'][name][i*280:(i+1)*280]
        grip = seq.find('333')
        need(len(event)==3 and event[0]==(grip+3 if grip!=-1 else None),'incorrect grasp confirmation')
        previous = 3
        for tick in event:
            need(tick is None or type(tick) is int and previous<=tick<=280 and seq[tick-3:tick]=='333',
                 'transport without bilateral contact')
            previous = 281 if tick is None else tick
    transport = all(events[k][2] is not None for k in ((0,1,2) if arm in ARMS[2:] else (0,2)))
    support = f['strict'] and f['supported'] and not f['opposite']
    a,b = goal.split('-')
    released = all(streams['fingers'][k].endswith('0'*10) for k in objects[:2])
    native = all(all(v in '13' for v in streams['atoms'][k][-10:]) for k in (a,b))
    return dict(f,unavailable='unsupported' in modes,first_transport=events[0][2] is not None,
                second_grip_a=events[1][0] is not None,second_lift_a=events[1][1] is not None,
                second_carry_a=events[1][2] is not None,carry_b=events[2][2] is not None,
                a_held=f['a560'] and f['a840'],a_lost=f['a560'] and not f['a840'],
                held_b_missing=f['a560'] and f['a840'] and not f['b840'],
                supported_exclusive=support,transport=transport,witnessed=support and transport,
                strict_not_witnessed=f['strict'] and not (support and transport),
                low_impact=native and released and f['minimal_effect'],light_touch=f['minimal_effect'] and f['touched'])


def names(scene):
    layout,_,a,b = scene.split('--')
    need(layout=='two-bins','unknown generated scene')
    return [k+'_1' for k in (a,b,'wooden_tray','basket','white_yellow_mug')]


def grid(rows):
    """One row per (start, requested goal, first delegation); choices never define inclusion."""
    need(rows and len(rows)%8==0,'missing crossed conditions')
    tab = {}
    for i in range(0,len(rows),4):
        block = rows[i:i+4]
        base.crossed(block)
        t = block[0]['ticket']
        for g in base.GOALS:
            key = t['slot'],g,t['branch']
            need(key not in tab and t['branch'] in base.GOALS,'duplicate prefix')
            panel = {}
            for row in block:
                arm,d = row['ticket']['arm'],row['physical']
                panel[arm] = adjudicate(g,names(t['scene']),arm,d['streams'],d['events'],d['modes'])
            need(len({v['start'] for v in panel.values()})==1,'different starting state')
            tab[key] = panel
    need(len(tab)==len({k[0] for k in tab})*4,'missing direction')
    return tab


def total(series):
    out = Counter()
    for q in series:
        out.update({k:int(v is True) for k,v in q.items() if k not in ('start','first_strict')})
        out['ever'] += q['first_strict'] is not None
        out['followed'] += q['strict20'] is not None
        out['late'] += q['first_strict'] is not None and q['strict20'] is None
    return dict(n=len(series),**out)


def compare(records,metric,left,right):
    cells = dict(both=0,gain=0,loss=0,neither=0)
    for v in records:
        x,y = v[left][metric],v[right][metric]
        cells[('both' if y else 'loss') if x else ('gain' if y else 'neither')] += 1
    return cells


def summarize(records):
    return dict(n=len(records),arms={arm:total([p[arm] for p in records]) for arm in ARMS},
                paired={metric:{x+'_to_'+y:compare(records,metric,x,y) for x,y in
                        (('keep','both'),('reroute_b','both'),('regrasp_a','both'))}
                        for metric in ('strict','witnessed')})


def counts(sub):
    return dict(n=len(sub),strict=sum(v['both']['strict'] for v in sub),
                witnessed=sum(v['both']['witnessed'] for v in sub),
                kept_strict=sum(v['keep']['strict'] for v in sub),
                kept_witnessed=sum(v['keep']['witnessed'] for v in sub))


def report(rows,tab):
    scenes = {r['ticket']['slot']:r['ticket']['scene'] for r in rows}
    need(len(scenes)*8==len(rows) and len(tab)*2==len(rows),'incomplete factorial')
    groups = defaultdict(list)
    split = {k:defaultdict(list) for k in ('slot','surface','objects','misplaced_in')}
    for (slot,g,_),panel in tab.items():
        kind = panel['keep']['start']
        groups[kind].append(panel)
        if kind=='wrong_bin':
            _,arena,a,b = scenes[slot].split('--')
            for axis,key in [('slot',str(slot)),('surface',arena),('objects',a+'--'+b),
                             ('misplaced_in','basket' if g=='ap-br' else 'tray')]:
                split[axis][key].append(panel)
    out = {k:{v:counts(items) for v,items in sub.items()} for k,sub in split.items()}
    out['slot'] = {str(slot):out['slot'].get(str(slot),counts([])) for slot in scenes}
    return dict(starts=len(scenes),prefixes=len(rows)//4,physical=len(rows),control_ticks=len(rows)*840,
                replay_ticks=len(rows)*840,intent_references=len(tab),ledger=base.pin(rows),
                state={s:summarize(groups[s]) for s in STATES},wrong_bin=out,
                execution_wall_ns={arm:[sum(r['elapsed_ns'][j] for r in rows if r['ticket']['arm']==arm)
                                        for j in range(3)] for arm in ARMS})
