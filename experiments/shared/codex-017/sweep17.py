"""Sweep all ten-step scoring windows ending between physical steps 280 and 345."""
import argparse
import json
from timing17 import HERE, matched, prev, save, window


def reason(goal, contacts):
    if not all(goal[-10:]):
        return 'outside'
    fields = set(int(x) for x in contacts[-10:])
    bits = sum(b for b in (1,2,4) if any(x & b for x in fields))
    return ['strict','target','basket','target_basket','other','target_other','basket_other','target_basket_other'][bits]


def sweep(stage):
    paired = {(r['model'],r['task'],r['init'],r['cell'],r['clock']):r for r in matched(stage)}
    series, transitions = [], []
    for line in (prev.HERE/stage/'audit.jsonl').read_bytes().splitlines():
        a = json.loads(line)
        m, i, j = a['stem'].split('-')
        key = m,int(i),int(j),a['cell']
        doc = json.loads((prev.PREV/stage/(a['stem']+'.json')).read_bytes())
        r, = [r for r in doc['rows'] if r['cell']==a['cell']]
        goal = [bool(x&8) for x in bytes.fromhex(r['paths']['A']['events'])]
        contacts = a['audit']['A']['contacts']
        by_step = {t:window(goal,contacts,t-110) for t in range(280,346)}
        for t, mode in [(280,'physical280'),(345,'original')]:
            assert all(v == paired[(*key,mode)]['handoff_'+k] for k,v in by_step[t].items())
        series.append((m,by_step))
        start, end = by_step[280], by_step[345]
        transitions.append(dict(model=m, task=int(i), init=int(j), cell=r['cell'],
                                start=reason(goal[:170],contacts[:170]), end=reason(goal,contacts),
                                strict_change=end['strict']-start['strict'],relaxed_change=end['relaxed']-start['relaxed']))
    summary = []
    for t in range(280,346):
        result = dict(physical=t,autonomous=t-110)
        for model in prev.MODELS:
            rows = [s[t] for m,s in series if m==model]
            result[model+'_n'] = len(rows)
            for k in ('inside','strict','relaxed','relaxed_only'):
                result[model+'_'+k] = sum(r[k] for r in rows)
        for k in ('strict','relaxed'):
            result['oft_minus_smol_'+k] = result['oft_'+k]-result['smol_'+k]
        summary.append(result)
    return summary,transitions


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage',choices=['dev','diagnostic'])
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    assert __debug__
    summary, transitions = sweep(args.stage)
    for name,rows in [('sweep',summary),('transitions',transitions)]:
        save(args.stage,name,rows,args.write)
    for key in ('strict','relaxed'):
        values = [r['oft_minus_smol_'+key] for r in summary]
        print(args.stage, key, 'OFT ahead / tied / Smol ahead:', sum(x>0 for x in values),
              values.count(0),sum(x<0 for x in values))
