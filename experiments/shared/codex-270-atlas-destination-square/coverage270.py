"""Deduplicate demonstrable assignments against measured requests, never against success alone."""
import argparse
from collections import defaultdict,Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import independent270 as check
from independent270 import digest,require,load


def census(ledger):
    prior = load(HERE/'overlap.json')
    require(digest(ledger)==prior['ledger']=='12ef33c54538b8b08001cedb36c3faef543802de58ceae0133676e50296064c8')
    seen = defaultdict(set)
    for x in ledger:
        if x['complete']:
            seen[x['semantic_id']].add(x['arena'])
    require(len(seen)==350)
    jobs,rows,split,old = check.inputs(True)
    report = check.recount(True)
    require(digest(report)==digest(load(HERE/'card.json')['core']))
    require(len({j['semantic'] for j in jobs}-set(seen))==prior['closed']['new_semantics']==32)
    require(len({j['semantic'] for j in split}-set(seen))==8)
    def group(work):
        physical = defaultdict(set)
        for j in work:
            physical[j['semantic']].add(j['scene'].split('--')[1])
        counts = Counter(len(v) for v in physical.values())
        new = sorted(set(physical)-set(seen))
        return dict(requests=len(work),starts=len({j['start'] for j in work}),meanings=len(physical),
                    seen_meanings=len(physical)-len(new),unmeasured_meanings=len(new),
                    new_ids=digest(new),unmeasured_requests=sum(j['semantic'] not in seen for j in work),
                    meanings_by_surfaces={str(k):counts[k] for k in range(1,5)})
    def intersection(work):
        return [j for j in work if j['slot'] in report['square_slots']]
    completed = intersection(jobs+split)
    require(len(completed)==4*len(report['square_slots'])==len({j['request'] for j in completed}))
    return dict(schema='atlas-witness-overlap-v1',ledger=prior['ledger'],source=report['receipts'],
                full_design=group(jobs+split),common_bin=group(intersection(jobs)),
                split_bin=group(intersection(split)),four_cells=group(completed),
                measured_meanings=len(seen),additional_policy_trials=0,admitted_model_requests=None)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('ledger',type=Path,help='requests.json emitted by inventory262.py')
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    import json
    doc = census(json.loads(args.ledger.read_bytes()))
    if args.write:
        with (HERE/'coverage.json').open('xb') as f:
            f.write(json.dumps(doc,sort_keys=True,separators=(',',':')).encode()+b'\n')
    require(digest(doc)==digest(load(HERE/'coverage.json')))
    print(digest(doc),doc['four_cells'])
