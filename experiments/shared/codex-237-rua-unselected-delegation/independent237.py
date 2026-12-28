"""Stdlib-only recount from receipt digests. Imports no scoring, model or simulation code."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import sys

HERE = Path(__file__).resolve().parent
SIX = HERE.parent/'codex-235-rua-tool-order-balance'
sys.path.insert(0,str(SIX))
from independent235 import OLD, WORDS, ORIGINAL, pin, prompt, get, need

RULE = 'majority_else_hold'
ROTATE = [WORDS[i:]+WORDS[:i] for i in range(3)]
ORDERS = ROTATE + [(x,z,y) for x,y,z in ROTATE]
NAMES = ['-'.join(order) for order in ORDERS]
GRAY = [sha256(bytes([127])*(256*256*3)).hexdigest()]*2


def add(bank, doc):
    for row,call in zip(doc['rows'],doc['calls'],strict=True):
        k = row['question']
        need(k not in bank and all(call[f]==row[f] for f in ('answer','packet','question')))
        need(call['stage']==2 and call['answer'] in ('HOLD','SAME','SWITCH','INVALID'))
        need(type(call['local_ns']) is type(row['wait_ns']) is int and 0<call['local_ns']<=row['wait_ns'])
        bank[k] = (row,call)


def previous():
    bank = {}
    for d,prefix in [(OLD,''),(SIX,'2b-')]:
        for name in ('pilot.json','rest.json.gz'):
            add(bank,get(d/(prefix+name)))
    need(len(bank)==354)
    return bank


def consensus(words):
    if 'INVALID' in words:
        return 'INVALID',False
    for word in ('SAME','SWITCH','HOLD'):
        if words.count(word)>3:
            return word,False
    return 'HOLD',True


def profile(seqs):
    action,position = Counter(),Counter()
    eligible = [s for s in seqs if 'INVALID' not in s]
    for seq in eligible:
        if min(seq)==max(seq):
            action[seq[0]] += 1
        for j in range(3):
            if [a[j].upper() for a in ORDERS]==seq:
                position[str(j+1)] += 1
    swaps = {}
    for i,name in enumerate(WORDS):
        cell = Counter((s[i],s[i+3]) for s in seqs if 'INVALID' not in (s[i],s[i+3]))
        swaps[name.upper()] = dict(resolved=sum(cell.values()),changed=sum(v for (a,b),v in cell.items() if a!=b),
                                   transitions={a+'->'+b:v for (a,b),v in cell.items()})
    return dict(inputs=len(seqs),resolved=len(eligible),fixed_action=action,fixed_position=position,
                neither=len(eligible)-sum(action.values())-sum(position.values()),swaps=swaps)


def recount(items,bank,historical):
    """items: (scene/goal, physical motion, pair of RGB digests); never a post-return outcome."""
    used,real,gray,controls = set(),{},{},{}
    original,visible = set(),[]
    for task,motion,rgb in items:
        need(motion not in real and len(set(rgb))==2 and not set(rgb)&set(GRAY))
        room,a,b = task['scene'].split('--')
        what = (a if task['goal'][0]=='a' else b).removeprefix('akita_').replace('_',' ')
        where = ('on the plate' if task['goal'][1]=='p' else
                 'in the basket' if room in ('main','living') else 'in the wooden tray')
        visible.append(dict(motion=motion,horizon=280,rgb=rgb,instruction=f'put the {what} {where}'))
        def ballot(images):
            result = []
            for order in ORDERS:
                h = prompt(task,order)
                k = sha256(bytes.fromhex(h+''.join(images))).hexdigest()
                need(k in bank and bank[k][1]['prompt']==h)
                used.add(k)
                if order in ROTATE:
                    original.add(k)
                result.append(bank[k][0]['answer'])
            return result
        real[motion] = ballot(rgb)
        gray[motion] = ballot(GRAY)
        text = prompt(task,WORDS)
        need(controls.setdefault(text,gray[motion])==gray[motion])
    votes = {k:consensus(s) for k,s in real.items()}
    menus,actions = {},{}
    for i,name in enumerate(NAMES+[RULE]):
        def choice(seq):
            return seq[i] if i<6 else consensus(seq)[0]
        picked = {k:choice(seq) for k,seq in real.items()}
        actions[name] = {k:v.lower() for k,v in picked.items()}
        a = [(w,choice(gray[k])) for k,w in picked.items() if 'INVALID' not in (w,choice(gray[k]))]
        b = [(w,votes[k][0]) for k,w in picked.items() if 'INVALID' not in (w,votes[k][0])]
        def compare(pairs):
            return dict(resolved=len(pairs),changed=sum(x!=y for x,y in pairs))
        diff = compare(b)
        diff.update(saved=b.count(('SAME','HOLD'))+b.count(('SWITCH','HOLD')),
                    added=b.count(('HOLD','SAME'))+b.count(('HOLD','SWITCH')),
                    changed_controller=b.count(('SWITCH','SAME'))+b.count(('SAME','SWITCH')))
        hist = Counter(picked.values())
        menus[name] = dict(actions=hist,retries=hist['SWITCH']+hist['SAME'],vs_gray=compare(a),vs_rule=diff)
    def charge(ids):
        return dict(questions=len(ids),host_ns=sum(bank[k][0]['wait_ns'] for k in ids),
                    worker_ns=sum(bank[k][1]['local_ns'] for k in ids))
    new,old = charge(used-historical),charge(used&historical)
    display = dict(schema='rua-unlabelled-handbacks-v1',returns=visible)
    base = pin(dict(schema=display['schema'],manifest=display,questions=sorted(original)))
    version = 'rua-unlabelled-six-order-v1'
    binding = pin(dict(protocol=version,parent=base,questions=sorted(used),rule=RULE))
    tally = dict(schema=version,pin=binding,returns=len(real),unique_observed=len(used)//6-len(controls),
                 questions=len(used),invalid_questions=sum(bank[k][0]['answer']=='INVALID' for k in used),
                 recorded_wait_ns=new['host_ns']+old['host_ns'],observed=profile(list(real.values())),
                 gray=profile(list(controls.values())),fallbacks=sum(v for _,v in votes.values()),menus=menus,
                 decisions=actions,physical_score=None)
    return dict(new=new,historical=old,actions=tally),used


def history():
    pairs = get(ORIGINAL/'plan.json')['pairs']
    views = get(ORIGINAL/'pilot.json')+get(ORIGINAL/'rest.json')
    items = [(t,m['receipt'],views[2*j+i]['rgb']) for j,t in enumerate(pairs) if j!=21
             for i,m in enumerate(t['motions'])]
    bank = previous()
    result,used = recount(items,bank,set(bank))
    sealed = get(SIX/'2b-actions.json')
    need(pin(sealed)=='e8ad6a97a220568df97b5f25d3d1ca2965b65bf73213744447665633807f8bc1')
    need(used==bank.keys() and all(result['actions']['decisions'][m]==sealed['actions']['decisions'][m] for m in NAMES))
    return result


def audit():
    hold = HERE.parent/'codex-201-rua-outcome-blind-holds'
    anchors = get(hold/'plan.json')['anchors']
    screen = get(hold/'screened.json')
    matching = get(HERE.parent/'codex-202-rua-matched-retry'/'plan.json')
    spec = get(HERE/'plan.json')
    ledger = get(HERE/'actions.json.gz')
    packets = get(HERE/'packets.json')
    need(pin(screen)==matching['screen'] and pin(matching)==spec['crossover'] and pin(spec)==ledger['plan'])
    need(pin(packets)==spec['packets'] and spec['prior']==ledger['prior']==pin(get(SIX/'2b-actions.json')))
    need(ledger['scheduled_starts']==68 and ledger['new_physical_trials']==0 and ledger['full_score'] is None)
    bank = previous()
    historical = set(bank)
    for part,filename in [('pilot','pilot.json'),('rest','rest.json.gz')]:
        doc = get(HERE/filename)
        need(doc['roster']==pin(spec) and doc['part']==part and pin(doc)==ledger['receipts'][part])
        need([r['question'] for r in doc['rows']]==spec[part])
        add(bank,doc)
    excluded = {4,5,22,23,68,69,98,99,118,119}
    need(screen['withheld']==matching['withheld']==sorted(excluded) and not screen['pending'])
    items,extra,known = [],[],[]
    for i,t in enumerate(anchors):
        if i in excluded:
            continue
        r = screen['ledger'][str(i)]
        need(r['parent']==t['receipt'])
        items.append((t,r['parent'],r['rgb']))
        if t['prior_return'] is None:
            extra.append(items[-1])
        else:
            known.append(i)
    need(known==ledger['overlapping_slots'] and len(known)==12 and len(items)==2*ledger['screened_starts']==126)
    for key,sample in [('screened',items),('outside_prior',extra)]:
        result,used = recount(sample,bank,historical)
        if key=='screened':
            need(used==packets.keys() and sorted(used&historical)==spec['reuse'] and used-historical==bank.keys()-historical)
            need(all(bank[k][0]['packet']==packets[k] for k in used))
            need(ledger[key]['actions']['pin']==spec['visible'])
        need(pin(result)==pin(ledger[key]))
    return pin(ledger)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--history',action='store_true')
    if parser.parse_args().history:
        print('historical choices only',pin(history()))
    else:
        print('sealed decisions',audit())
