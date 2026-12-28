"""Optional post-hoc directional breakdown from the committed scores. No new observations."""
import argparse
import json

import card212 as c

CARD = '8d2f4429a80a86a05d8e3c9ddd3c2236ba6fb0b8f10ee7938c2e6d1ea9a1ac76'


def recount():
    report = c.check()
    c.need(c.sha(c.encode(report))==CARD,'unbound score')
    first,rest = [c.read(c.HERE/f'{p}.json') for p in ('pilot','rest')]
    panels = {}
    for m in c.MODELS:
        rows = first[m]['rows']+rest[m]['rows']
        data = c.api.score(c.manifest(),rows,c.frozen()[0]['packets'],with_directions=True)
        panels[m] = data.pop('directions')
        expected = {k:v for k,v in report['models'][m].items() if k not in ('gate','worker_ns')}
        c.need(c.encode(data)==c.encode(expected),'original tally changed')
        for mode,cells in panels[m].items():
            totals = data['modes'][mode]
            for field in ('cells','correct','invalid','false_accept','false_reject'):
                total = sum(v[field] for v in cells.values())
                reference = totals[field] if field in totals else sum(v[field] for v in totals['by_order'].values())
                c.need(total==reference,'direction counts disagree with sealed margins')
    return dict(card=CARD,post_hoc=True,new_calls=0,panels=panels)


def display(report):
    print('212 | false accepts (actual ON, requested OFF / actual OFF, requested ON) | same legal answer as gray')
    for m,modes in report['panels'].items():
        for name in c.api.MODES:
            cells = modes[name]
            errors = [str(cells[k]['false_accept'])+'/'+str(cells[k]['cells'])
                      for k in ('on_requested_off','off_requested_on')]
            same = sum(v['same_valid_answer_as_gray'] for v in cells.values())
            print(m,name,*errors,'|',str(same)+'/'+str(sum(v['cells'] for v in cells.values())))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--json',action='store_true')
    args = ap.parse_args()
    doc = recount()
    if args.json:
        print(json.dumps(doc,indent=2,sort_keys=True))
    else:
        display(doc)
