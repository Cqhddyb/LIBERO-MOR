"""Independent check using named finger maps and sliding slices. No model dependencies."""
import argparse
import csv
import json
from pathlib import Path
import sys
from release_scores import release_scores

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / 'codex-015'
sys.path.insert(0, str(PREV))
from crosscheck15 import recompute


def table(root, name):
    with (root / (name + '.csv')).open(encoding='utf8', newline='') as f:
        return list(csv.DictReader(f))


def verify(stage):
    root = HERE / stage
    rows = table(root, 'conditions')
    idx = {(r['model'],r['task'],r['init'],r['cell'],r['arm']):r for r in rows}
    assert len(idx) == len(rows) == (40 if stage == 'dev' else 480)
    prior = table(PREV / stage, 'conditions')
    for old in prior:
        r = idx[old['model'],old['task'],old['init'],old['cell'],old['arm']]
        assert r['strict'] == old['placed_end'] and r['strict_first'] == old['placed_first']
        assert r['confirmed'] == old['confirmed']
    sets = {}
    for line in (root / 'audit.jsonl').read_bytes().splitlines():
        rec = json.loads(line)
        key = (*rec['stem'].split('-'), rec['cell'])
        assert key not in sets
        sets[key] = {}
        for folder, arms in [(PREV/stage, 'ABC'), (root, 'DE')]:
            doc = json.loads((folder / (rec['stem']+'.json')).read_bytes())
            item, = [x for x in doc['rows'] if x['cell'] == key[3]]
            for arm in arms:
                src = item['paths'][arm]
                events = bytes.fromhex(src['events'])
                masks = rec['audit'][arm]['masks']
                result = release_scores([bool(x & 8) for x in events[-10:]], masks,
                                        target=item['target'], allowed_receivers={'basket_1'})
                r = idx.pop((*key, arm))
                assert r['next8'] == src['next8']
                for field in ('strict','relaxed','relaxed_only'):
                    assert int(r[field]) == result[field]
                assert int(r['inside']) == result['goal_maintained']
                assert int(r['basket_last10']) == result['contact_steps'].get('basket_1', 0)
                h = item['h']
                first, _ = recompute(events, h)
                for field in ('touch','near','regrasp','relift'):
                    assert r[field+'_first'] == str(first.get(field,''))
                    assert int(r[field]) == (field in first)
                assert r['strict_first'] == str(first.get('placed',''))
                code = rec['audit'][arm]['contacts']
                window = ''.join('Y' if v & 8 and int(c) & 5 == 0 else '.'
                                 for v,c in zip(events[h:],code[h:],strict=True))
                start = window.find('Y'*10)
                if start < 0:
                    assert not r['relaxed_first'] and not r['outside_later']
                else:
                    assert int(r['relaxed_first']) == start+10
                    assert int(r['outside_later']) == any(not v & 8 for v in events[h+start+10:])
                sets[key][arm] = r
    assert not idx

    def selected(row):
        subset = row['subset']
        def keep(k):
            if k[0] != row['model']:
                return False
            if subset == 'all':
                return True
            if subset in ('confirmed','unresolved'):
                return bool(int(sets[k]['A']['confirmed'])) == (subset == 'confirmed')
            op, task = subset.split('_')
            assert op in ('omit','task')
            return (op == 'task') == (k[1] == task)
        keys = {k for k in sets if keep(k)}
        assert len(keys) == int(row['n'])
        return keys

    for r in table(root, 'summary'):
        sample = [sets[k][r['arm']] for k in selected(r)]
        for col in ('strict','relaxed','inside','relaxed_only','touch','regrasp','relift','near'):
            assert sum(int(x[col]) for x in sample) == int(r[col])
        for col in ('strict_first','relaxed_first','outside_later','basket_steps','other_steps','basket_last10'):
            assert sum(int(x[col] or 0) > 0 for x in sample) == int(r[col+'_n'])
    for r in table(root, 'effects'):
        keys = selected(r)
        x,y = r['pair'].split('-')
        pos, neg = [{k for k in keys if sets[k][a][r['outcome']] == '1'} for a in (x,y)]
        assert (len(pos-neg),len(neg-pos),len(pos & neg),len(keys-pos-neg)) == tuple(
            int(r[k]) for k in ('gain','loss','both','neither'))
        assert sum(sets[k][x]['next8'] != sets[k][y]['next8'] for k in keys) == int(r['changed_next8'])
        assert r['net_pp'] == (str(round(100*(len(pos)-len(neg))/len(keys),3)) if keys else '')
    for r in table(root, 'interaction'):
        keys = selected(r)
        b,c,d,e = [sum(int(sets[k][a][r['outcome']]) for k in keys) for a in 'BCDE']
        assert b+c-d-e == int(r['total'])
        assert r['interaction_pp'] == (str(round(100*(b+c-d-e)/len(keys),3)) if keys else '')
    for r in table(root, 'motion'):
        part = [x for x in rows if r['model'] == x['model'] and r['arm'] == x['arm'] and
                (r['group'] == 'all' or x[r['group']] == '1')]
        n = len(part)
        assert n == int(r['n'])
        for unit in ('mm','deg'):
            vals = sorted(float(x[r['interval']+'_'+unit]) for x in part)
            if n:
                assert vals[-1] == float(r['max_'+unit])
                assert (vals[(n-1)//2]+vals[n//2])/2 == float(r['median_'+unit])
            else:
                assert r['max_'+unit] == r['median_'+unit] == ''
        for a,b in ((5,2),(10,5),(20,10)):
            inside = sum(float(x[r['interval']+'_mm']) <= a and float(x[r['interval']+'_deg']) <= b for x in part)
            assert n - inside == int(r[f'over_{a}mm_or_{b}deg'])
    print('Verified named masks, first events, counts, contrasts and motion summaries:',stage,len(rows))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Do not use -O')
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['dev', 'diagnostic'])
    verify(parser.parse_args().stage)
