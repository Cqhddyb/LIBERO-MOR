"""A second reader for the fixed 560-tick transport receipts. Standard library only."""
from collections import Counter
import gzip
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-459-atlas-oft-native-pairs'
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_atlas_entry as atlas
from vla_diag_atlas_receipts import check,load,pin,require

PLAN = '6c5bdb08c6d7696c1f17f90f3c12869647072806a44032bdaab7db0269e9a96d'
REPORT = 'ee114e3c2b7d4edef24e15ab70b6a9e972fb5c9420efefd8263d69549b4e096c'
PACKED = '87ee61a5d9fd6cbf8588c75ccf013353edd30a3d06e34290e176771e9a616fc3'
ROUTES = ('direct','delegate','alternate')


def tally(route,row,commands):
    writes,grants = row['writes'],row['grants']
    require(route in ROUTES and len(writes)==70,'wrong delivery length')
    handbacks = iter(grants)
    counts = Counter()
    for i,receipt in enumerate(writes):
        start = 8*i
        skill = route=='delegate' or (route=='alternate' and i%2==0)
        writer = 'skill' if skill else 'direct'
        require(pin(receipt)==pin(dict(writer=writer,start=start,requested=8,executed=8,acknowledged=8,
                                        status='completed',wall_reached=False)), 'invalid delivery receipt')
        counts[writer+'_ticks'] += receipt['executed']
        if skill:
            end = start+8
            event = next(handbacks,None)
            require(pin(event)==pin(dict(start=start,limit=end,end=end,physical_can_act=end<560,
                                         remaining=560-end,returned=True,reason='completed')),'bad grant')
            if end==560:
                counts['terminal'] += 1
            else:
                counts['next_direct' if writes[i+1]['writer']=='direct' else 'redelegated'] += 1
    require(len(grants)*8==counts['skill_ticks'],'unaccounted grant')
    observed = dict(counts)
    for k in ('skill_ticks','direct_ticks','terminal','next_direct','redelegated'):
        observed.setdefault(k,0)
    observed.update(returns=len(grants),usable_returns=counts['next_direct']+counts['redelegated'],blocks=len(writes))
    camera = dict(captures=2*len(writes),hits=2*len(grants),requests=2*(len(writes)+len(grants)))
    expected = dict(observed,commands=commands,camera=camera,trace=pin([writes,grants]))
    require(pin(expected)==pin(row['summary']),'different delivery, transition or capture accounting')
    return Counter(**observed,**camera)


def example():
    plan = load((HERE/'plan.json').read_bytes())
    prior = load((PREV/'pair.json').read_bytes())
    seal = load((HERE/'seal.json').read_bytes())
    packed = (HERE/'routes.json.gz').read_bytes()
    require(pin(plan)==PLAN and pin(prior)==plan['original'] and sha256(packed).hexdigest()==PACKED and
            seal==dict(plan=PLAN,report=REPORT,compressed=PACKED),'wrong archive or source pair')
    doc = load(gzip.decompress(packed))
    require(pin(doc)==REPORT and doc['plan']==PLAN and len(doc['rows'])==2,'unregistered report')
    catalog = atlas.inventory('full')
    stats = {name:Counter() for name in ROUTES}
    for ref,item,record in zip(prior['rows'],plan['rows'],doc['rows'],strict=True):
        receipt = ref['receipt']
        ticket = receipt['ticket']
        check(catalog[ticket['request']],receipt,ticket,8)
        actions = receipt['result']['physical']['commands_sha256']
        require(ticket['key']==item['episode'] and item['binding']==record['binding'] and
                actions==item['binding']['commands'] and record['width']==8 and record['autonomous'] is False and
                set(record['routes'])==set(ROUTES) and record['success'] is record['pace'] is None,
                'different actor, tape, action window or evidence type')
        for route,values in stats.items():
            values.update(tally(route,record['routes'][route],actions))
    return dict(panel='fidelity',example=True,certified=False,report_sha256=REPORT,clock='offline',
                notice='OpenVLA-OFT | recorded data and fixed routing, not an autonomous policy or a new trial.',
                requests=2,starts=1,source_ticks=1120,autonomous=False,new_model_calls=0,new_physics=0,
                success=None,pace=None,nonternary_grip_ticks=sum(x['binding']['nonternary_grip_ticks'] for x in plan['rows']),
                routes={k:dict(v) for k,v in stats.items()}),doc


def text_card(c):
    lines = ['fidelity | 2 opposing instructions, 1 start, 560 ticks per direction',c['notice'],
             'Path | Direct + skill ticks | Returns (next direct / redelegated / terminal) | RGB source + hits']
    for name in ROUTES:
        r = c['routes'][name]
        lines.append(f"{name} | {r['direct_ticks']} + {r['skill_ticks']} | {r['returns']} "
                     f"({r['next_direct']} / {r['redelegated']} / {r['terminal']}) | {r['captures']} + {r['hits']}")
    lines.append(f"Non-ternary native grip values: {c['nonternary_grip_ticks']}/{c['source_ticks']}. No Pace estimate.")
    return '\n'.join(lines)
