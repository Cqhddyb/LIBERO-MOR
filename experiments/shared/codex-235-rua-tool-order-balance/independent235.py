"""Rebuild text and question IDs from the original scene and hand-back. No scorer imports."""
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


def audit():
    motions = get(ORIGINAL/'plan.json')['pairs']
    views = get(ORIGINAL/'pilot.json')+get(ORIGINAL/'rest.json')
    actions = get(HERE/'2b-actions.json')
    report = get(HERE/'2b-card.json')
    physical = get(HERE.parent/'codex-199-rua-crossover-retry'/'card.json')
    need(pin(actions)==report['decisions']=='e8ad6a97a220568df97b5f25d3d1ca2965b65bf73213744447665633807f8bc1')
    need(pin(physical)==report['physical']=='78278b95b41f31f9c3a84060032fbaa5c51774cdd2974904e3bddc1c62cf0c06')
    forks = physical['paired']['by_return']
    calls = {}
    for d,name in [(OLD,'pilot.json'),(OLD,'rest.json.gz'),(HERE,'2b-pilot.json'),(HERE,'2b-rest.json.gz')]:
        doc = get(d/name)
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
        switch = 0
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
                arm = {'same':source,'switch':'b' if source=='a' else 'a','hold':'hold'}[word]
                chosen[key] = forks[key][arm]
                used[key] += int(chosen[key]['strict'])
            switch += int(both[0]!=both[1])
        need(set(real)==set(forks) and len(controls)==13 and real==actions['actions']['decisions'][label])
        decision = actions['actions']['menus'][label]
        need(decision['real']==Counter(w.upper() for w in real.values()) and
             decision['gray']==Counter(w.upper() for w in controls.values()) and switch==decision['changed_on_other_return'])
        totals = {f:sum(r[f] for r in chosen.values()) for f in ('strict','supported','calls')}
        need(totals==report['conditional']['per_menu'][label])
        tables[order] = real,controls,chosen
    need(len(asked)==len(calls)==354 and asked==calls.keys())
    for i,word in enumerate(WORDS):
        x,y = WORDS[(i+1)%3],WORDS[(i+2)%3]
        left,right = tables[word,x,y],tables[word,y,x]
        def diff(idx):
            return sum(v!=right[idx][k] for k,v in left[idx].items())
        for idx,group in enumerate(('real','gray')):
            need(diff(idx)==actions['actions'][group]['swaps'][word.upper()]['changed'])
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
        for k in sample:
            if all(t[idx][k]==sample[k] for t in tables.values()):
                held[sample[k].upper()] += 1
            for pos in range(3):
                if all(t[idx][k]==o[pos] for o,t in tables.items()):
                    positions[str(pos+1)] += 1
        need(counts['fixed_action']==held and counts['fixed_position']==positions and
             counts['neither']==len(sample)-sum(held.values())-sum(positions.values()))
    wide = report['conditional']['across_orders']
    need((wide['all_six'],wide['mixed'],wide['none'])==(sum(v==6 for v in used.values()),
         sum(0<v<6 for v in used.values()),sum(not v for v in used.values())))
    need(wide['uniform_strict_per_return']==dict(numerator=sum(used.values()),denominator=276))
    need(wide['uniform_calls_per_return']==dict(numerator=sum(x['calls'] for _,_,t in tables.values()
                                                              for x in t.values()),denominator=276))
    return dict(card=pin(report),questions=len(asked),returns=len(forks),menus=len(tables),
                wins_per_return=dict(Counter(used.values())))


if __name__=='__main__':
    print(json.dumps(audit(),sort_keys=True))
