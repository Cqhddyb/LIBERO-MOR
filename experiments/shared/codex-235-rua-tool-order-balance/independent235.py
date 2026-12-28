"""Rebuild text and question IDs from the original scene and hand-back. No scorer imports."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent/'codex-192-rua-learned-return-check'
OLD = HERE.parent/'codex-232-rua-conditioned-delegation'
WORDS = ('hold','same','switch')


def need(ok):
    if not ok:
        raise ValueError('six-order recount mismatch')


def get(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw)


def pin(obj):
    return sha256(json.dumps(obj,separators=(',',':'),sort_keys=True,allow_nan=False).encode()).hexdigest()


def prompt(pair,order):
    arena,a,b = pair['scene'].split('--')
    what = (a if pair['goal'][0]=='a' else b).removeprefix('akita_').replace('_',' ')
    where = ('on the plate' if pair['goal'][1]=='p' else
             'in the basket' if arena in ('main','living') else 'in the wooden tray')
    text = ('A robot skill has returned control. This does not certify success. '
            'The first image is the current front view and the second is the current wrist view.\n'
            f'User task: put the {what} {where}.\n'
            'Choose how to use the last 280 ticks (14 simulated seconds) to leave the requested object '
            'released at the requested destination at the end. The world will not reset. '
            'HOLD sends zero arm increments and keeps the last gripper command. '
            'SAME starts the previous learned controller afresh on the user task from the current state. '
            'SWITCH starts a different learned controller afresh on the user task from the current state. '
            'All actions consume the same remaining ticks. Output exactly one word: '
            +'{}, {} or {}.'.format(*(w.upper() for w in order)))
    return sha256(text.encode()).hexdigest()


SEALED = {'2b':'e8ad6a97a220568df97b5f25d3d1ca2965b65bf73213744447665633807f8bc1',
          '8b':'98a5839261b5468fef53c130abfc7bc46505d882893d7115e1152aaf3adf4b7e'}


def audit(model='2b'):
    need(model in SEALED)
    motions = get(ORIGINAL/'plan.json')['pairs']
    views = get(ORIGINAL/'pilot.json')+get(ORIGINAL/'rest.json')
    actions = get(HERE/f'{model}-actions.json')
    report = get(HERE/f'{model}-card.json')
    physical = get(HERE.parent/'codex-199-rua-crossover-retry'/'card.json')
    need(pin(actions)==report['decisions']==SEALED[model] and report['worker']==actions['worker']==model)
    need(pin(physical)==report['physical']=='78278b95b41f31f9c3a84060032fbaa5c51774cdd2974904e3bddc1c62cf0c06')
    forks = physical['paired']['by_return']
    calls = {}
    parent = HERE.parent/'codex-200-rua-three-way-delegation'
    old = ([OLD/'pilot.json',OLD/'rest.json.gz'] if model=='2b' else
           [parent/'first_answers.json',parent/'other_answers.json.gz'])
    newer = [HERE/f'{model}-pilot.json',HERE/f'{model}-rest.json.gz']
    need([pin(get(path)) for path in newer]==actions['receipts'])
    for path in old+newer:
        doc = get(path)
        need(doc['gate']['profile']['model']==get(HERE/'plan.json')['workers'][model]['model'])
        for item,r in zip(doc['calls'],doc['rows'],strict=True):
            k = item['question']
            need(k not in calls and all(item[f]==r[f] for f in ('question','answer','packet')))
            calls[k] = item
    gray = sha256(bytes([127])*(256*256*3)).hexdigest()*2
    asked = set()
    tables = {}
    used = Counter()
    for order in permutations(WORDS):
        label = '-'.join(order)
        real, controls, chosen = {}, {}, {}
        switch = resolved = 0
        for i,pair in enumerate(motions):
            if i==21:
                continue
            text = prompt(pair,order)
            def choice(rgb):
                q = sha256(bytes.fromhex(text+rgb)).hexdigest()
                need(calls[q]['prompt']==text)
                asked.add(q)
                return calls[q]['answer'].lower()
            controls[prompt(pair,WORDS)] = choice(gray)
            both = []
            for j,m in enumerate(pair['motions']):
                frame = views[2*i+j]
                key = m['receipt']
                need(frame['ticket']['replay']==key and frame['end']==m['end'] and key not in real)
                source = 'a' if m['source']=='tbd' else 'b'
                need(forks[key]['source']==source)
                word = choice(''.join(frame['rgb']))
                both.append(word)
                real[key] = word
                if word=='invalid':
                    continue
                arm = {'same':source,'switch':'b' if source=='a' else 'a','hold':'hold'}[word]
                chosen[key] = forks[key][arm]
                used[key] += int(chosen[key]['strict'])
            if 'invalid' not in both:
                resolved += 1
                switch += int(both[0]!=both[1])
        need(set(real)==set(forks) and len(controls)==13 and real==actions['actions']['decisions'][label])
        decision = actions['actions']['menus'][label]
        need(decision['real']==Counter(w.upper() for w in real.values()) and
             decision['gray']==Counter(w.upper() for w in controls.values()) and
             (switch,resolved)==(decision['changed_on_other_return'],decision['pairs_resolved']))
        totals = None if len(chosen)!=len(forks) else {f:sum(r[f] for r in chosen.values())
                                                        for f in ('strict','supported','calls')}
        need(totals==report['conditional']['per_menu'][label])
        tables[order] = real,controls,chosen
    need(len(asked)==len(calls)==354 and asked==calls.keys())
    for i,word in enumerate(WORDS):
        x,y = WORDS[(i+1)%3],WORDS[(i+2)%3]
        left,right = tables[word,x,y],tables[word,y,x]
        def diff(idx):
            return sum(v!=right[idx][k] for k,v in left[idx].items() if 'invalid' not in (v,right[idx][k]))
        for idx,group in enumerate(('real','gray')):
            need(diff(idx)==actions['actions'][group]['swaps'][word.upper()]['changed'])
        if len(left[2])!=len(forks) or len(right[2])!=len(forks):
            need(report['conditional']['swaps'][word.upper()] is None)
            continue
        pairs = [(v,right[2][k]) for k,v in left[2].items()]
        changes = dict(gains=sum(not a['strict'] and b['strict'] for a,b in pairs),
                       losses=sum(a['strict'] and not b['strict'] for a,b in pairs),changed=diff(0),
                       calls_delta=sum(b['calls']-a['calls'] for a,b in pairs))
        need(changes==report['conditional']['swaps'][word.upper()])
    for idx,group in enumerate(('real','gray')):
        sample = tables[WORDS][idx]
        counts = actions['actions'][group]
        held = Counter()
        positions = Counter()
        valid = [k for k in sample if all(t[idx][k]!='invalid' for t in tables.values())]
        need(counts['resolved']==len(valid))
        for k in valid:
            if all(t[idx][k]==sample[k] for t in tables.values()):
                held[sample[k].upper()] += 1
            for pos in range(3):
                if all(t[idx][k]==o[pos] for o,t in tables.items()):
                    positions[str(pos+1)] += 1
        need(counts['fixed_action']==held and counts['fixed_position']==positions and
             counts['neither']==len(valid)-sum(held.values())-sum(positions.values()))
    wide = report['conditional']['across_orders']
    if any(len(t[2])!=len(forks) for t in tables.values()):
        need(wide is None)
        return dict(card=pin(report),questions=len(asked),returns=len(forks),menus=len(tables),wins_per_return=None)
    need((wide['all_six'],wide['mixed'],wide['none'])==(sum(v==6 for v in used.values()),
         sum(0<v<6 for v in used.values()),sum(not v for v in used.values())))
    need(wide['uniform_strict_per_return']==dict(numerator=sum(used.values()),denominator=276))
    need(wide['uniform_calls_per_return']==dict(numerator=sum(x['calls'] for _,_,t in tables.values()
                                                              for x in t.values()),denominator=276))
    return dict(card=pin(report),questions=len(asked),returns=len(forks),menus=len(tables),
                wins_per_return=dict(Counter(used.values())))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--model',choices=['2b','8b'],default='2b')
    print(json.dumps(audit(ap.parse_args().model),sort_keys=True))
