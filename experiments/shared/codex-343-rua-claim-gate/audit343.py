"""Independent strict recount: original (not end-only) answers in 154 plus 225 request IDs."""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(ok):
    if not ok:
        raise ValueError('independent count or source mismatch')


def original(path, digest):
    raw = (HERE.parent/path).read_bytes().replace(b'\r\n',b'\n')
    check(sha256(raw).hexdigest()==digest)
    return json.loads(raw)


def compare(summary, rows):
    check(len(rows)==summary['requests'])
    check(summary['arms'].keys()=={'2B','8B'})
    paired = summary['pairs']['2B->8B']
    predicted = Counter()
    equal = 0
    for a,b in rows:
        success = ''.join(str(int(x['strict'])) for x in (a,b))
        gated = ''.join(str(int(x['strict'] and x['before']=='DONE')) for x in (a,b))
        predicted[success,gated]+=1
        equal += a['original_question']==b['original_question']
    check(paired['same_last_question']==equal)
    for pre,post in product(('11','10','01','00'),repeat=2):
        check(paired['gate']['physical_to_verified'][pre][post]==predicted[pre,post])
        check(paired['physical'][pre]==sum(predicted[pre,k] for k in ('11','10','01','00')))
    differences = []
    for name,entries in zip(('2B','8B'),zip(*rows,strict=True),strict=True):
        tab = Counter((e['strict'],e['before']) for e in entries)
        profile = summary['arms'][name]
        report = profile['claims']
        tp,fp,fn = tab[True,'DONE'],tab[False,'DONE'],tab[True,'FAILED']
        check(profile['physical']['count']==tp+fn and report['done']['count']==tp+fp)
        check(report['verified_done']['count']==tp and report['false_among_done']['count']==fp)
        check(report['failed_among_positive']['count']==fn)
        differences.append((tp,fp))
    (t0,f0),(t1,f1) = differences
    line = paired['gate']['sensitivity']
    check((line['delta_true_done'],line['delta_false_done'])==(t1-t0,f1-f0))
    tie = line['tie_at']
    if tie is not None:
        cost = Fraction(*tie)
        check(cost>=0 and t1-cost*f1==t0-cost*f0 and f1!=f0)
    else:
        check(f1==f0 or (t1-t0)*(f1-f0)<0)


def audit():
    source = original('codex-154-rua-report-alignment/aligned.json',
                      '749ebbec86fa04dae92a8845b993946be0a2ef5ea06f999d333a25dd5ab13a91')
    roster = original('codex-225-rua-judge-target/plan.json',
                      '26140f99a6f76b0376448ed63cf4eda5bca065ddb6bb050871f3ea41fa87207e')
    for split,part,n in [('dev','development',8), ('transfer','transfer',32)]:
        def read(label):
            return json.loads((HERE/'examples'/f'{split}-{label}.json').read_bytes())
        card, plan, stored = map(read, ('card','plan','records'))
        trials = roster['panels']['living'][part]['plan']['trials']
        entries = source[split]['rows']
        rows = list(zip(entries['2b'],entries['8b'],strict=True))
        check(len(trials)==len(rows)==n and len(stored)==2*n and card['order']==['2B','8B'])
        groups = {}
        for i,(record,req,trial,pair) in enumerate(zip(card['by_request'],plan['requests'],trials,rows,strict=True)):
            check(record['request']==req['id']==trial['id'])
            check(req['condition']==('blocked' if trial['interrupted'] else 'normal'))
            check(req['goal']==sha256(json.dumps(trial['final']).encode()).hexdigest())
            for j,row in enumerate(pair):
                obs = stored[2*i+j]
                check(row['goal']==trial['final'] and row['condition']==req['id'])
                check(groups.setdefault(row['layout'],req['start'])==req['start'])
                check(row['strict'] is obs['physical']['strict'] and row['original_question']==obs['report']['question'])
                check(record['reports']['labels'][j]==obs['report']['answer']==row['before'])
                check(record['physical']['strict'][j]==str(int(row['strict'])))
                check(record['reports']['verified']['strict'][j]==str(int(row['strict'] and row['before']=='DONE')))
        check(len(set(groups.values()))==len(groups)==n//8)
        compare(card['all']['strict'],rows)
        for fault in (False,True):
            compare(card['conditions']['blocked' if fault else 'normal']['strict'],
                    [r for t,r in zip(trials, rows, strict=True) if t['interrupted']==fault])
        for layout,key in groups.items():
            rest = [r for r in rows if r[0]['layout']!=layout]
            item = card['leave_one_start_out'][key]
            if rest:
                compare(item['strict'],rest)
            else:
                check(item is None)
        print(split,n,'pairs: both original reports, all transitions, conditions and layout omissions matched')


if __name__=='__main__':
    audit()
