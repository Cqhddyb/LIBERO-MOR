"""Independent descriptive recount of 220. Standard library only; no model or task database."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIVE = ROOT.parent/'codex-218-rua-visual-interrupt'
BANK = ROOT.parent/'codex-219-rua-rebuild-interrupt'


def load(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix=='.gz' else data)


def require(value):
    if not value:
        raise ValueError('unmatched public evidence')


def dataset():
    original = load(LIVE/'plan.json')
    plan = load(ROOT/'plan.json')
    ask = plan['plan']['workers']['8b']['report']
    require(ask==plan['plan']['workers']['2b']['report'])
    lookup = {}
    for item in load(BANK/'complete.json')['records']:
        trial = item['trial']
        start = trial['start']
        package,direction = original['goals'][trial['goal']]
        views = item['inputs'][0]['views']
        require(views==item['inputs'][1]['views'])
        for q,text in enumerate([*original['instructions'],ask]):
            key = sha256(sha256(text.encode()).digest()+bytes.fromhex(''.join(views))).hexdigest()
            require(key not in lookup and (q==2 or key==item['inputs'][q]['question']))
            lookup[key] = (start,direction,package,q)
    require(set(lookup)==set(plan['packets']) and len(set(lookup.values()))==192)
    answers = {'2b':{},'8b':{}}
    for phase in ('pilot','rest'):
        for line in load(LIVE/f'live-{phase}.json.gz')['rows']:
            row = line['host']
            key = row['question']
            require(row['packet']==plan['packets'][key] and key not in answers['2b'] and lookup[key][3]!=2)
            answers['2b'][key] = row['answer']
        for model,batch in load(ROOT/f'{phase}.json').items():
            for row in batch['calls']:
                key = row['question']
                require(row['packet']==plan['packets'][key] and key not in answers[model])
                require(model!='2b' or lookup[key][3]==2)
                answers[model][key] = row['answer']
    gap = load(ROOT/'interruption.json')['stopped8']['reservation']['question']
    require(set(answers['8b'])==set(lookup)-{gap} and set(answers['2b'])==set(lookup))
    return {m:{lookup[k]:v for k,v in rows.items()} for m,rows in answers.items()},lookup[gap]


def recount(grid,gap):
    actions = Counter()
    names = Counter()
    bundles = [defaultdict(list) for _ in range(3)]
    for start,direction,obj in product(range(16),(-1,1),range(2)):
        label = grid[start,direction,obj,2]
        names[label] += 1
        identified = label==('BOX','CAN')[obj]
        wrong = missing = masked = False
        for want in range(2):
            k = start,direction,obj,want
            masked |= k==gap
            if k not in grid:
                missing = True
                continue
            expected = 'CONTINUE' if want==obj else 'WITHDRAW'
            wrong |= grid[k]!=expected
            actions[grid[k]] += 1
            actions['correct'] += grid[k]==expected
        for groups,key in zip(bundles,[(start,direction,obj),(start,direction),(start//2,direction)],strict=True):
            groups[key].append((identified,wrong,missing,masked))
    result = dict(names=dict(names),actions=dict(actions))
    for name,groups in zip(('per_prefix','paired','mirrored'),bundles,strict=True):
        table = Counter()
        for items in groups.values():
            identify,wrong,missing,masked = zip(*items)
            table['reports'] += all(identify)
            table['min_actions'] += not any(wrong) and not any(missing)
            table['max_actions'] += not any(wrong)
            if not any(masked):
                table[('neither','actions_only','report_only','both')[2*int(all(identify))+int(not any(wrong))]] += 1
        result[name] = dict(table)
    return result


def audit():
    data,gap = dataset()
    return {m:recount(grid,gap) for m,grid in data.items()}


if __name__=='__main__':
    print(json.dumps(audit(),sort_keys=True))
