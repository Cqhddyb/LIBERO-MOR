"""Independent public receipt recount. Python 3.10+, no project imports, images or emulator."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import struct

D = Path(__file__).resolve().parent


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def require(test):
    if not test:
        raise ValueError('invalid takeover evidence')


def parse(data):
    def unique(items):
        require(len(dict(items))==len(items))
        return dict(items)
    return json.loads(data,object_pairs_hook=unique)


def inspect(p,route):
    proc = p['process']
    term = proc['terminal']
    window = p['endpoint']['window'][['ap','ar','bp','br'].index(route)]
    require(len(window)==10 and set(window)<=set('0123'))
    placed = all(int(k)%2 for k in window)
    support = all(k=='3' for k in window)
    target, = proc['stable_grips']
    contacts = term['terminal_contact_steps']
    safe = proc['collateral']['contact_ticks']<=2 and all(max(r['max_mm'],r['max_deg'])<=10+1e-9
                                                for r in proc['collateral']['by_body'].values())
    strict = placed and not contacts
    tolerant = placed and target not in contacts and safe
    require(strict is term['strict'] and tolerant is proc['quality']['tolerant'] and term['horizon']==280)
    t = term['strict_first']
    require((t is None and not strict) or (type(t) is int and 10<=t<=280))
    follow = t is not None and 280-t>=20
    require(term['followed'] is follow and (term['strict20'] is None)==(not follow))
    follow_status = 'never' if t is None else 'late' if not follow else 'strict20' if term['strict20'] else 'lost'
    return dict(strict=strict,tolerant=tolerant,supported=support,strict_supported=strict and support,
                other_run3=term['other_run3'],held_at_return=p['mask']==3),t,follow_status


def recount():
    plan = parse((D/'plan.json').read_bytes())
    reference = gzip.decompress((D.parent/'codex-135-rua-physical-action-tree'/'leaves.json.gz').read_bytes())
    original = parse(reference)
    pilot = parse((D/'pilot.json').read_bytes())
    rest = parse(gzip.decompress((D/'rest.json.gz').read_bytes()))
    card = parse((D/'card.json').read_bytes())
    require(sha256(reference).hexdigest()==plan['bank']=='7f4ecbf9d6d5e36b840647549bc64da3e8b1a2b2cd4809a1a68311d0860831d1')
    require(digest(plan)==card['plan']=='6face46dd82ff32a3c9f3facac4e76f1a0ca59aa10f72e03c69eb802dfd2357b')
    require(digest(pilot)==card['pilot']=='c13e2ad7204b752771ca4979291039537c6f3244318dcf051b47bbff671257f8')
    require(digest(rest)==card['rest'] and len(rest)==19 and len(pilot)==2 and len(plan['trials'])==40)
    rows = [r for pair in [pilot,*rest] for r in pair]
    groups = {}
    for index,(ticket,row) in enumerate(zip(plan['trials'],rows,strict=True)):
        require(row['ticket']==dict(ticket,roster=digest(plan)) and ticket['index']==index*2+1)
        ref = original[ticket['index']]
        require(digest(ref)==ticket['baseline'])
        old, current = ref['physical'],row['physical']
        label = ticket['route']
        base = old['outcomes'][label]
        common = old['common']
        require(digest(current)==row['replay'] and current['prefixes']==common['prefixes'] and
                current['mask']==base['target_mask'] and ticket['original']==common['requested'])
        require(common['commands']!=current['commands'] and common['requested']!=current['requested'])
        require(old['first_tail']==sha256(struct.pack('<7f',0,0,0,0,0,0,-1)*20).hexdigest() and
                current['block']==sha256(bytes(560)).hexdigest())
        require([(g['start'],g['end'],g['can_act'],g['returned']) for g in row['grants']]==
                [(0,140,True,True),(140,240,True,True),(260,280,False,True)])
        before = dict(process=base['process'],mask=base['target_mask'],endpoint=common['endpoint'])
        key = ('development' if ticket['layout']==0 else 'transfer','blocked' if ticket['blocked'] else 'normal')
        groups.setdefault(key,[]).append((inspect(before,label),inspect(current,label),common['states']!=current['states']))
    for (split,scenario),data in groups.items():
        row = card['splits'][split][scenario]
        require(row['routes']==len(data)==(4 if split=='development' else 16))
        require(row['states_changed']==sum(x[2] for x in data))
        for event in data[0][0][0]:
            counts = Counter((x[0][event],y[0][event]) for x,y,_ in data)
            require(row['events'][event]==dict(before=counts[True,True]+counts[True,False],
                    after=counts[True,True]+counts[False,True],lost=counts[True,False],gained=counts[False,True]))
        clock = row['first_strict']
        deltas = Counter(str(y[1]-x[1]) for x,y,_ in data if x[1] and y[1])
        require(clock['delta_ticks']==dict(deltas) and clock['comparable']==sum(deltas.values()))
        for ix,name in enumerate(('baseline','omitted_inverse')):
            counts = Counter(pair[ix][2] for pair in data)
            require(clock[name]==dict(never=counts['never'],late=counts['late'],strict20=counts['strict20'],
                                     followed=counts['strict20']+counts['lost']))
    require(len(groups)==4 and card['trials']==card['references_reused']==40 and card['ticks']==11200 and
            card['closures']==120 and card['actionable']==80 and card['agent_score'] is None and not card['new_agent_queries'])
    return digest(card)


if __name__=='__main__':
    print('238 | 40 paired gripper controls |',recount())
