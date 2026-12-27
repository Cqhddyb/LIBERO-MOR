"""Independent recount of route eligibility, transmission fidelity, timed physical outcomes and hand-back."""
from collections import Counter
import sys

from transfer175 import DEV_CONTROLS, HERE, motion, read, verify_dev
from gate175 import ROOMS, encode, need, save, sha
from vla_diag_rua_skill_coverage import coverage, fraction


def summarize(batch):
    registered = [d['job']['primary'] for d,row,metrics in batch]
    routes = [(d['job']['primary'],d['route'],m['strict'] if m else None) for d,_,m in batch]
    result = coverage(registered,routes)
    valid = [(row,m) for d,row,m in batch if m]
    total = len(valid)
    ledgers = [x for row,_ in valid for x in row['motion']['grants']]
    counts = Counter()
    for _,m in valid:
        counts.update(m)
    need(counts['n']==total==result['augmented']['verified'] and len(ledgers)==total*3 and
         counts['strict']+counts['lost']==counts['ever_strict'],'incomplete physical evidence')
    ns = sum(row['wall_ns'] for row,_ in valid)
    return dict(routes=result,executed=total,replayed=total,commands=total*280,
                returns=fraction(sum(g['returned'] for g in ledgers),len(ledgers)),
                actionable=sum(g['can_act'] for g in ledgers),control_wall_ns=ns,sim_s=total*14,
                wall_minus_sim_ns=ns-total*14_000_000_000,events=dict(counts),
                follow20=fraction(counts['strict20'],counts['followed']),loss=fraction(counts['lost'],counts['ever_strict']))


def paired(batch):
    matched,distinguished = 0,0
    for first,second in zip(batch[::2],batch[1::2],strict=True):
        a,b = (motion.request(x[0]) for x in (first,second))
        need((a.scene_id,a.init,a.goal[0])==(b.scene_id,b.init,b.goal[0]) and a.goal[1]+b.goal[1]=='pr',
             'wrong pair of destinations')
        if not first[2] or not second[2]:
            continue
        need(first[1]['motion']['physical']['prefix']==second[1]['motion']['physical']['prefix'],
             'unequal pickup')
        matched+=1
        distinguished+=all(x[2]['strict'] and x[2]['supported'] and
                          not x[1]['motion']['physical']['endpoint']['predicates'][other.goal]
                          for x,other in [(first,b),(second,a)])
    return dict(registered=len(batch)//2,matched=matched,both_exclusive=fraction(distinguished,matched))


def panel(split,dec,rows):
    values = motion.verify_panel(dec,rows)
    batch = list(zip(dec,rows,values,strict=True))
    primary = read(HERE/(split+'_vision.json'))['rows']
    aux = [x for x in read(HERE/(split+'_extra.json'))['rows'] if x is not None]
    rooms = {k:[x for x in batch if x[0]['job']['room']==k] for k in ROOMS}
    return dict(binding=sha(encode(rows)),all=summarize(batch),paired=paired(batch),
                by_room={k:dict(**summarize(group),paired=paired(group)) for k,group in rooms.items()},
                by_receiver={goal:summarize([x for x in batch if x[0]['job']['goal'][1]==suffix])
                             for goal,suffix in [('plate','p'),('wooden_tray','r')]},
                by_tool={label:summarize([x for x in batch if x[0]['route']==label])
                         for label in ('primary','added') if any(x[0]['route']==label for x in batch)},
                sensing={k:dict(calls=len(group),worker_wall_ns=sum(r['ns'] for r in group))
                         for k,group in [('primary',primary),('additional',aux)]})


def build():
    verify_dev()
    return dict(schema='rua-hybrid-tray-175-v1',plan=sha(encode(motion.locked())),agent_calls=0,
                dev=panel('dev',motion.development(),read(HERE/'dev_controls.json',DEV_CONTROLS)),
                transfer=panel('transfer',motion.transfer(),read(HERE/'transfer_controls.json')))


def check():
    data = build()
    need(encode(data)==encode(read(HERE/'card.json')),'published report drift')
    return data


def display(card):
    for split in ('dev','transfer'):
        x = card[split]['all']
        c = x['routes']
        print('175 forced tray',split,'available',c['primary']['available']['n'],'->',c['augmented']['available']['n'],
              'of',c['registered'],'verified strict',c['augmented']['strict_among_verified'],
              'returns',x['returns']['n'],'actionable',x['actionable'])


if __name__=='__main__':
    if sys.argv[1:]==['--write']:
        save(HERE/'card.json',build())
    display(check())
