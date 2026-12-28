"""Standard-library paired decision audit. Reconstruct both ballots from prompt and view digests."""
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import independent243 as large
from independent243 import HERE, base, get, need, pin

WORDS = ('HOLD','SAME','SWITCH')


def recount(ballots):
    """ballots: one ((observed, gray), (observed, gray)) per hand-back, never per question."""
    def annotate(pair):
        real,gray = pair
        word,fallback = base.consensus(real)
        ok = word!='INVALID'
        def delta(x,y):
            return (x!=y) if 'INVALID' not in (x,y) else None
        positions = [list(order).index(w.lower()) for order,w in zip(base.ORDERS,real,strict=True)] if ok else []
        choices = real+[word]
        blank = gray+[base.consensus(gray)[0]]
        return dict(fixed_action=real.count(real[0])==6 if ok else None,
                    fixed_position=min(positions)==max(positions) if ok else None,
                    fallback=fallback if ok else None, actions=choices,
                    swaps=[delta(real[j],real[j+3]) for j in range(3)],
                    changed=[delta(u,v) for u,v in zip(choices,blank,strict=True)])
    rows = [(annotate(l),annotate(r)) for l,r in ballots]
    def binary(f):
        hist = dict.fromkeys(['both','left_only','right_only','neither','unresolved'],0)
        for left,right in rows:
            x,y = f(left),f(right)
            if x is None or y is None:
                hist['unresolved']+=1
            elif x and y:
                hist['both']+=1
            elif x or y:
                hist['left_only' if x else 'right_only']+=1
            else:
                hist['neither']+=1
        hist['resolved'] = len(rows)-hist['unresolved']
        return hist
    def matrix(j,majorities=False):
        table = {x:dict.fromkeys(WORDS,0) for x in WORDS}
        stats = dict.fromkeys(['resolved','unresolved','added_retry','removed_retry','changed_controller'],0)
        for left,right in rows:
            if majorities and not (left['fallback'] is False and right['fallback'] is False):
                continue
            x,y = left['actions'][j],right['actions'][j]
            if 'INVALID' in (x,y):
                stats['unresolved']+=1
                continue
            stats['resolved']+=1
            table[x][y]+=1
            if x!=y:
                stats['added_retry' if x=='HOLD' else 'removed_retry' if y=='HOLD' else 'changed_controller']+=1
        return dict(matrix=table,**stats)
    result = {key:binary(lambda r:r[key]) for key in ('fixed_action','fixed_position','fallback')}
    result['swapped_tail'] = {w:binary(lambda r:r['swaps'][j]) for j,w in enumerate(WORDS)}
    result['menus'] = {k:dict(matrix(j),vs_gray=binary(lambda r:r['changed'][j]))
                       for j,k in enumerate(base.NAMES+[base.RULE])}
    result['both_majorities'] = matrix(-1,True)
    return result


def audit():
    bindings = get(HERE/'bindings.json')
    small_id,large_id = base.audit(),large.audit()
    second,_,packets,_ = large.bank('rest')
    first = base.previous()
    for file in ('pilot.json','rest.json.gz'):
        base.add(first,get(base.HERE/file))
    need(bindings==dict(left=small_id,right=large_id,packets=pin(packets)))
    ledgers = [get(f/'actions.json.gz') for f in (base.HERE,HERE)]
    need(ledgers[0]['overlapping_slots']==ledgers[1]['overlapping_slots'])
    past = HERE.parent/'codex-201-rua-outcome-blind-holds'
    anchors,screen = get(past/'plan.json')['anchors'],get(past/'screened.json')
    result = dict(schema='rua-243-matched-decisions-v1',bindings=bindings,scheduled_starts=68,
                  new_physical_trials=0,full_score=None)
    for group,n in (('screened',126),('outside_prior',114)):
        ballots = []
        used = set()
        for i,t in enumerate(anchors):
            if i in screen['withheld'] or (group=='outside_prior' and t['prior_return'] is not None):
                continue
            view = screen['ledger'][str(i)]
            def ballot(bank,rgb):
                answers = []
                for order in base.ORDERS:
                    h = base.prompt(t,order)
                    key = sha256(bytes.fromhex(h+''.join(rgb))).hexdigest()
                    need(key in packets and bank[key][0]['packet']==packets[key] and bank[key][1]['prompt']==h)
                    answers.append(bank[key][0]['answer'])
                    used.add(key)
                return answers
            ballots.append([(ballot(b,view['rgb']),ballot(b,base.GRAY)) for b in (first,second)])
        need(len(ballots)==n and (group!='screened' or used==packets.keys()))
        card = dict(schema='rua-matched-choices-v1',pin=ledgers[0][group]['actions']['pin'],returns=n,
                    physical_score=None,unique_packets=len(used),**recount(ballots))
        clocks = {}
        for side,bank,ledger in zip(('left','right'),(first,second),ledgers,strict=True):
            section = ledger[group]
            need(section['actions']['pin']==card['pin'])
            clocks[side] = {k:section[k] for k in ('new','historical')}
            card[side] = dict(recorded_wait_ns=sum(bank[k][0]['wait_ns'] for k in used),
                              invalid_questions=sum(bank[k][0]['answer']=='INVALID' for k in used))
        result[group] = dict(starts=n//2,clocks=clocks,choices=card)
    need(pin(result)==pin(get(HERE/'comparison.json')))
    return result


if __name__=='__main__':
    result = audit()
    print('Verified paired decisions only:',pin(result))
    for label in ('screened','outside_prior'):
        r = result[label]['choices']
        print(label,r['returns'],'fixed choice',r['fixed_action'],'fallback',r['fallback'])
        print('Rule (rows left, columns right):',r['menus'][base.RULE]['matrix'])
