"""Reconstruct 8B question/answer identities and charge clocks from raw receipts. Stdlib only."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-237-rua-unselected-delegation'))
import independent237 as base
from independent237 import pin, need, get, add, SIX

PANEL = '8bdad956c24f49fa3f05d6b674e530bac3c01ed186a2564dac68b9fb80612121'


def bank(part):
    spec = get(HERE/'plan.json')
    need(pin(spec)==PANEL and part in ('pilot','rest'))
    earlier = HERE.parent/'codex-200-rua-three-way-delegation'
    data,refs = {},{}
    files = (earlier/'first_answers.json',earlier/'other_answers.json.gz',SIX/'8b-pilot.json',SIX/'8b-rest.json.gz')
    for f in files:
        block = get(f)
        need(block['gate']['profile']['model']==spec['worker']['model'])
        add(data,block)
    history = set(data)
    packets = get(base.HERE/'packets.json')
    need(len(history)==354 and pin(packets)==spec['packets'] and sorted(packets.keys()&history)==spec['reuse'])
    for label,file in (('pilot','pilot.json'),('rest','rest.json.gz')):
        block = get(HERE/file)
        need(block['part']==label and block['roster']==PANEL and block['gate']['profile']==spec['worker'])
        need([v['question'] for v in block['rows']]==spec[label])
        need(len(block['gate']['checks'])==2 and all(pin({k:v for k,v in row.items() if k!='local_ns'})==spec['gate']
                                                    for row in block['gate']['checks']))
        add(data,block)
        refs[label] = pin(block)
        if label==part:
            break
    need(all(data[k][0]['packet']==packets[k] for k in packets.keys()&data.keys()))
    return data,history,packets,refs


def audit(part='rest'):
    data,historical,wires,refs = bank(part)
    spec = get(HERE/'plan.json')
    hold = HERE.parent/'codex-201-rua-outcome-blind-holds'
    screen = get(hold/'screened.json')
    matching = get(HERE.parent/'codex-202-rua-matched-retry'/'plan.json')
    need(pin(screen)==matching['screen'] and pin(matching)==spec['crossover'] and
         screen['withheld']==matching['withheld']==[4,5,22,23,68,69,98,99,118,119] and not screen['pending'])
    included,extra,known = [],[],[]
    for i,t in enumerate(get(hold/'plan.json')['anchors']):
        if i in screen['withheld'] or (part=='pilot' and i not in (0,1)):
            continue
        row = screen['ledger'][str(i)]
        need(row['parent']==t['receipt'])
        included.append((t,row['parent'],row['rgb']))
        if t['prior_return'] is None:
            extra.append(included[-1])
        else:
            known.append(i)
    first,used = base.recount(included,data,historical)
    if part=='pilot':
        need(len(included)==2 and sorted(used)==spec['pilot'] and len(used)==18)
        return refs,first['new']
    out = get(HERE/'actions.json.gz')
    need(used==wires.keys() and used-historical==data.keys()-historical and pin(spec)==out['plan']
         and out['prior']==pin(get(SIX/'8b-actions.json')) and out['receipts']==refs and out['full_score'] is None
         and out['new_physical_trials']==0 and out['scheduled_starts']==68 and out['screened_starts']==63
         and out['overlapping_slots']==known and len(extra)==114 and len(included)==126)
    need(pin(out['screened'])==pin(first) and pin(base.recount(extra,data,historical)[0])==pin(out['outside_prior']))
    return pin(out)


if __name__=='__main__':
    print(audit(*sys.argv[1:]))
