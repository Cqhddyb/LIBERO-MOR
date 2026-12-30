"""Recount measured evidence or grade an external side-selection log on exactly the same views."""
import argparse
import gzip
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import exposure297, missing297
from read297 import p, need, pin, read, HERE, gate, verify, FIT, PARTIAL, choices

SEALS = {'train':'83af28013cfcbdc49931b6e9931779dff10df28727def679e4593b33a6846ab2',
         'partial':'2e9eaf8e64d516b6442053dcfe5140f5720f805b4969fea2ebcf1377ea2769bf'}
PROOF = 'f8cfa2795573c83144a0520b7d0ec167f4b7d7e5f2e35ec5cf24beb26a42eb6b'
COUNTS = ('selected','first_correct','grip','lift','carry','strict','followed','strict20','tolerant','other_run3')
BLOCKS = {'mixed':32,'both_supervised':8,'both_held':8}


def validate():
    data = {}
    for name,digest in SEALS.items():
        raw = gzip.decompress((HERE/(name+'-events.json.gz')).read_bytes())
        rows = json.loads(raw)
        need(p.encode(rows)+b'\n'==raw and pin(rows)==digest,'changed event stream')
        data[name] = rows
    fit = gate(data['train'])
    need(fit['passed'] and verify('partial',data['partial'],PARTIAL)==SEALS['partial'],'incomplete physics')
    need(len({r['physical']['actions'] for rows in data.values() for r in rows})==122,'reused actions')
    jobs,views = missing297.accepted()
    reject = read(HERE/'coverage.json')
    proof = exposure297.run(reject['rows'])
    need(pin(proof)==PROOF and proof==read(HERE/'exposure.json'),'sampled supervision mismatch')
    return fit,jobs,views,data['partial']


def blank(views,jobs):
    return {choices.query_key(n,v):'INVALID' for j,v in zip(jobs,views,strict=True) for n in p.pair(j)}


def count(items,planned):
    n = len(items)
    need(n<=planned,'increased denominator')
    totals = {k:sum(v[k] for v in items) for k in COUNTS}
    bounds = {k:[totals[k],totals[k]+planned-n] for k in ('selected','strict')}
    return dict(planned=planned,observed=n,missing=planned-n,invalid=sum(v['invalid'] for v in items),
                counts=totals,possible_counts=bounds)


def both(pairs,planned):
    need(len(pairs)<=planned and all(len(q)==2 for q in pairs),'pair denominator')
    totals = {k:sum(a[k] and b[k] for a,b in pairs) for k in ('selected','strict','tolerant')}
    return dict(planned=planned,observed=len(pairs),missing=planned-len(pairs),counts=totals,
                possible_counts={k:[n,n+planned-len(pairs)] for k,n in totals.items()},
                identical_choices=sum(not (a['invalid'] or b['invalid']) and a['action']==b['action'] for a,b in pairs))


def result(side,right,pair,which):
    need(side in (*p.SIDES,'INVALID'),'unsupported or missing choice')
    if side=='INVALID':
        return dict(action=side,invalid=True,**dict.fromkeys(COUNTS,False))
    score = pair[p.SIDES.index(side)]['physical']['scores'][which]
    return dict(action=side,invalid=False,selected=side==right,first_correct=score['first_correct'],
                grip=score['grip'] is not None,lift=score['lift'] is not None,carry=score['carry'] is not None,
                strict=score['strict'],tolerant=score['tolerant'],followed=score['strict20'] is not None,
                strict20=score['strict20'] is True,other_run3=score['other_run3'])


def assess(inputs,answers,arm=None):
    """A new worker has no inferred supervision status. Each packet must have an explicit answer."""
    fit,jobs,views,rows = inputs
    need(arm in (None,'X','Y') and type(answers) is dict and set(answers)==set(blank(views,jobs)),'packet coverage')
    groups = {k:[] for k in BLOCKS} if arm else {'all':[]}
    different = {'supervised':[],'held':[]}
    by_key = {}
    for i,(j,v) in enumerate(zip(jobs,views,strict=True)):
        names = p.pair(j)
        present = [p.group(n)==arm for n in names]
        block = ('both_supervised' if all(present) else 'mixed' if any(present) else 'both_held') if arm else 'all'
        r = []
        for u,n in enumerate(names):
            key = choices.query_key(n,v)
            res = result(answers[key],v['sides'][n],rows[2*i:2*i+2],u)
            need(key not in by_key,'reused packet')
            by_key[key] = res
            r.append(res)
            if block=='mixed':
                different['supervised' if present[u] else 'held'].append(res)
        groups[block].append(r)
    summary = {}
    for k,group in groups.items():
        planned = BLOCKS[k] if arm else 48
        summary[k] = dict(singles=count([x for pair in group for x in pair],planned*2),paired=both(group,planned))
        if k=='mixed':
            summary[k].update({key:count(vals,planned) for key,vals in different.items()})
    return summary,by_key


def compare(a,b):
    need(set(a)==set(b),'comparison keys')
    return {k:dict(gained=sum(not a[q][k] and b[q][k] for q in a),lost=sum(a[q][k] and not b[q][k] for q in a))
            for k in ('selected','strict','tolerant')}


def card(inputs):
    fit,jobs,views,rows = inputs
    answers = read(HERE/'partial-choices.json')
    need(pin(answers)==PARTIAL,'wrong answers')
    ctrl = {choices.query_key(n,v):v['sides'][n] for j,v in zip(jobs,views,strict=True) for n in p.pair(j)}
    result = dict(schema='rua-exclusion-missing-audit-v1',evidence=SEALS,fit=fit,complete_validation_score=None,
                  supervised_evidence=PROOF,cameras=missing297.COVERAGE,choices=PARTIAL,
                  physical_control=assess(inputs,ctrl)[0]['all'],arms={})
    for arm in p.GROUPS:
        d = answers[arm]['decisions']
        options,processed = {},{}
        for rule in ('copy','exclude','correct_side'):
            selected = ctrl if rule=='correct_side' else {r['query']:r[rule] for r in d}
            options[rule],processed[rule] = assess(inputs,selected,arm)
            if rule!='correct_side':
                held = options[rule]['both_held']['paired']
                need(held['identical_choices']==held['observed'] and not held['counts']['selected'],
                     'unexpected name sensitivity for unseen pair')
        options['copy_to_exclude'] = compare(processed['copy'],processed['exclude'])
        result['arms'][arm] = options
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['verify','template','grade'])
    parser.add_argument('file',nargs='?',type=Path)
    args = parser.parse_args()
    need((args.mode=='verify')==(args.file is None),'template or grade requires a file')
    inputs = validate()
    doc = card(inputs)
    need(pin(doc)==pin(read(HERE/'card.json')),'frozen counts changed')
    if args.mode=='template':
        p.write(args.file,blank(inputs[2],inputs[1]))
    elif args.mode=='grade':
        choices_file = json.loads(args.file.read_bytes(),object_pairs_hook=exposure297.vis.target.strict_object)
        print(json.dumps(assess(inputs,choices_file)[0],indent=2))
    else:
        print('verified',pin(doc),'physical branches:',len(inputs[-1]),'complete:',doc['complete_validation_score'])
        for arm,data in doc['arms'].items():
            for rule in ('copy','exclude','correct_side'):
                for block in BLOCKS:
                    x = data[rule][block]
                    print(arm,rule,block,'both strict',x['paired']['counts']['strict'],'/',x['paired']['observed'],
                          'possible',x['paired']['possible_counts']['strict'],'of',x['paired']['planned'])


if __name__=='__main__':
    main()
