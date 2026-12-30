"""Cross-check arm pairs using physical observations. This program never runs the controller."""
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-293-rua-split-repair')]
import audit293 as a
from audit293 import pin,need,valid,load,dump,GOALS
import vla_diag_rua_receiver_motion as m

PILOT = '1f82a6d472008a1ddcfebda39c2c5721ec26446e694b75b857353c9064930786'
PLAN = 'eeecd8c1900bf869b4f94b9cb7b687b5c377525c4ca52c4e1cc9df3c8fdfc327'


def independent(row,rec):
    """One chronological pass. No set intersections or calls to the primary event detector."""
    d,t = row['physical'],row['ticket']
    box = 'basket' if t['branch']=='ar-bp' else 'tray'
    key = 'ar' if box=='basket' else 'ap'
    s = d['streams']
    names = a.card.names(t['scene'])[:4]
    roles = ['a','b','tray','basket']
    events = {name:dict.fromkeys(('grip','lift','carry','departed')) for name in roles}
    streak = dict.fromkeys(roles,0)
    joint = []
    for j in range(280):
        carrying = False
        for name,obj in zip(roles,names,strict=True):
            byte = rec['motion'][name]['bits'][j]
            streak[name] = streak[name]+1 if s['fingers'][obj][j+280]=='3' else 0
            flags = events[name]
            if byte!='0' and flags['departed'] is None:
                flags['departed'] = j+1
            if streak[name]<3:
                continue
            flags['grip'] = flags['grip'] or j+1
            if byte in '37':
                flags['lift'] = flags['lift'] or j+1
            if byte=='7':
                flags['carry'] = flags['carry'] or j+1
                if name==box:
                    carrying = True
        if carrying and rec['motion']['a']['bits'][j]=='7' and s['atoms'][key][j+280]=='3':
            joint.append(j+1)
    check = dict(by_body=events,joint=joint[0] if joint else None,joint_samples=len(joint),
                 joint_no_grip=bool(joint) and events['a']['grip'] is None)
    need(pin(check)==pin(rec['events']) and rec['origin']==box,'different motion recount')


def bind(rows,records,phase):
    offset = 0 if phase=='pilot' else 32
    out = []
    for i,(p,r) in enumerate(zip(rows[1::2],records,strict=True)):
        index = offset+2*i+1
        key = p['ticket']['key']
        ticket = dict(index=index,key=key,token=pin([m.VERSION,a.PLAN,index,key]))
        need(set(r)=={'ticket','positions','record'} and pin(r['ticket'])==pin(ticket) and valid(r['positions'])
             and pin(r['record'])==pin(m.measure_row(p,r['record']['motion'])),'displaced motion evidence')
        independent(p,r['record'])
        out.append((p,r['record']))
    return out


def observations(group,tab):
    rows = []
    for (blank,control),(p,rec) in zip(group[::2],group[1::2],strict=True):
        t = p['ticket']
        need(blank['ticket']['arm']=='reroute_b' and t['arm']=='both' and
             all(blank['ticket'][k]==t[k] for k in ('slot','branch','source','handback','scene','reset')) and
             control['origin']==rec['origin'],'unmatched intervention')
        g = GOALS[1-GOALS.index(t['branch'])]
        pair = tab[t['slot'],g,t['branch']]
        origin = rec['origin']
        o = rec['events']
        vessel = o['by_body'][origin]
        active = vessel['carry'] is not None
        passive = o['joint_no_grip']
        first = pair['both']
        f = first['strict']
        transported = first['second_carry_a']
        strict = first['supported_exclusive']
        atoms = p['physical']['streams']['atoms']
        same = lambda k: all(x in '13' for x in atoms[k][-10:])
        flags = dict(strict=f,exclusive_supported=strict,witnessed=first['witnessed'],
                     idle_strict=pair['reroute_b']['strict'],
                     idle_carry=control['events']['by_body'][origin]['carry'] is not None,
                     idle_departure=control['events']['by_body'][origin]['departed'] is not None,
                     idle_joint=control['events']['joint'] is not None,
                     box_departure=vessel['departed'] is not None,box_grip=vessel['grip'] is not None,
                     box_lift=vessel['lift'] is not None,box_carry=active,a_carry=transported,
                     both_carry=active and transported,joint=o['joint'] is not None,joint_no_grip=passive,
                     a_both_bins=same('ap') and same('ar'),b_both_bins=same('bp') and same('br'),
                     opposite=first['opposite'],target_support=first['supported'])
        flags.update({'strict_and_'+k:f and flags[k] for k in ('box_carry','joint','joint_no_grip','a_carry',
                      'a_both_bins','b_both_bins','opposite','target_support')})
        flags.update(witnessed_joint=first['witnessed'] and passive,
                     strict_without_transport=f and not transported,
                     strict_no_grip_exclusive=passive and strict,strict_no_grip_conflict=passive and f and first['opposite'])
        need(not flags['witnessed_joint'],'passive-only transport counted as regrasp')
        rows.append(dict(slot=t['slot'],branch=t['branch'],state=first['start'],origin=origin,flags=flags,
                         original_box={k:v for k,v in rec['motion'][origin].items() if k!='bits'}))
    return rows


def summarize(obs):
    def count(rows):
        return dict(n=len(rows),**{k:sum(item['flags'][k] for item in rows) for k in obs[0]['flags']})
    wrong = [x for x in obs if x['state']=='wrong_bin']
    groups = {box:count([x for x in wrong if x['origin']==box]) for box in ('basket','tray')}
    cases = [x['original_box'] for x in wrong if x['flags']['strict_and_joint_no_grip']]
    ranges = {k:[min(x[k] for x in cases),max(x[k] for x in cases)] for k in cases[0]} if cases else None
    return dict(pairs=len(obs),instrumented_replays=len(obs)*2,new_episodes=0,all=count(obs),
                by_state={k:count([x for x in obs if x['state']==k]) for k in a.card.STATES},
                wrong_bin_by_origin=groups,strict_passive_wrong_bin_range_um=ranges,per_pair=pin(obs))


def report(phase,seal,parent_seal):
    need(phase in a.PHASES and (phase!='pilot' or seal==PILOT),'unknown phase')
    src = a.checked(phase,parent_seal)
    ref = a.report(phase,parent_seal)
    doc = load(HERE/(phase+'.json.gz'),seal)
    obs = observations(bind(src,doc,phase),a.card.grid(src))
    summary = summarize(obs)
    for k,g in summary['by_state'].items():
        h = ref['state'][k]
        need(g['n']<=h['n'] and (k!='wrong_bin' or g['n']==h['n'] and all(g[m]==h['arms']['both'][m]
             for m in ('strict','witnessed'))),'different population')
    return dict(summary,seal=seal,parent=parent_seal)


def full(transfer,src):
    a.full(src)
    tickets = [v['ticket'] for name,digest in zip(a.PHASES,(PILOT,transfer),strict=True)
               for v in load(HERE/(name+'.json.gz'),digest)]
    need(pin(tickets)==PLAN,'changed sample')
    return dict(version=m.VERSION,plan=PLAN,dev=report('pilot',PILOT,a.PILOT),transfer=report('rest',transfer,src))


if __name__=='__main__':
    need(sys.argv[1:] in (['pilot'],['verify']),'use pilot or verify')
    if sys.argv[1]=='pilot':
        print(dump(report('pilot',PILOT,a.PILOT)).decode())
    else:
        from seal294 import REST,CARD
        from seal293 import REST as PARENT
        doc = full(REST,PARENT)
        need(pin(doc)==pin(load(HERE/'card.json',CARD)),'different motion totals')
        print(dump(doc).decode())
