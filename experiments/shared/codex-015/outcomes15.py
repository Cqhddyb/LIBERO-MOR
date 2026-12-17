"""Disjoint descriptive outcomes for paths B and C. Use the registered 015 event predicates."""
import argparse
import csv
from collections import Counter
from pathlib import Path

from score15 import report

HERE = Path(__file__).resolve().parent
CATEGORIES = ('stable_end','stable_lost','relift_no_stable','regrasp_no_relift',
              'touch_no_regrasp','near_no_touch','no_near_or_touch')


def category(row):
    if row['placed_end'] == '1':
        assert row['placed_first']
        return 'stable_end'
    for field,label in zip(('placed','relift','regrasp','touch','near'),CATEGORIES[1:6],strict=True):
        if row[field+'_first']:
            return label
    return 'no_near_or_touch'


def counts(rows):
    for model in ('smol','oft'):
        for subset,flag in (('all',None),('confirmed','1'),('unresolved','0')):
            for arm in ('B','C'):
                matches = [r for r in rows if r['model']==model and r['arm']==arm
                           and (flag is None or r['confirmed']==flag)]
                c = Counter(map(category,matches))
                assert sum(c.values()) == len(matches)
                yield dict(model=model,subset=subset,arm=arm,n=len(matches),**{k:c[k] for k in CATEGORIES})


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Do not use -O')
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev','diagnostic'])
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    root = HERE / args.stage
    with (root/'conditions.csv').open(encoding='utf8',newline='') as f:
        content = report(counts(list(csv.DictReader(f))))
    path = root/'outcomes.csv'
    if args.write:
        path.write_bytes(content.encode())
    else:
        assert path.read_text(encoding='utf8') == content
