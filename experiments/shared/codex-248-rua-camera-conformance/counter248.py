"""Counterfactual read routing on verified image digests only. No raw bytes or sensor access."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent/'codex-247-rua-role-camera'
sys.path.insert(0,str(PREVIOUS))
import card247 as trusted
from card247 import need, pin, encode, read


def count(records):
    rows = list(records)
    combined = dict(requests=len(rows),source_mismatch=0,same_pixels=0,extra_visible=0,missing_visible=0)
    for result in rows:
        if result!='correct_role':
            combined['source_mismatch'] += 1
            combined[result] += 1
    return combined


def simulate(pair):
    # Both real services have to pass the original audit before *one* path is selected.
    arm = next(row for row in pair['arms'] if row['mode']=='fanout')
    g = pair['group']
    sequence,first,events = [],{},[]
    for j,(front,wrist,right,left) in enumerate(arm['views']):
        order = ['planner','skill'] if (g+j)%2==0 else ['skill','planner']
        for role in order+order[::-1]:
            for camera,owner,full,narrow in [('agentview','planner',front,right),('robot0_eye_in_hand','skill',wrist,left)]:
                key = (10*j,camera)
                wanted = full if role==owner else narrow
                sequence.append([10*j,role,camera,wanted])
                origin,got = first.setdefault(key,(role,wanted))
                if origin==role:
                    label = 'correct_role'
                elif got==wanted:
                    label = 'same_pixels'
                else:
                    label = 'missing_visible' if role==owner else 'extra_visible'
                events.append((camera,origin,label))
    need(pin(sequence)==arm['deliveries'] and len(first)==arm['captures'] and len(events)==arm['requests'],
         'inconsistent source, sequence or cost')
    return events


def measure(split):
    ledger = read(PREVIOUS/('pilot.json' if split=='pilot' else 'transfer.json.gz'))
    card = trusted.audit(split,ledger)
    need(pin(card)==pin(read(PREVIOUS/(split+'-card.json'))),'unverified source card')
    all_events = []
    by_route = []
    for pair in ledger['pairs']:
        events = simulate(pair)
        all_events.extend(events)
        by_route.append(dict(group=pair['group'],**count(e[2] for e in events)))
    strata = {c+':'+r:count(label for camera,role,label in all_events if (camera,role)==(c,r))
              for c in ('agentview','robot0_eye_in_hand') for r in ('planner','skill')}
    return dict(protocol='counterfactual-first-published-per-camera-v1',split=split,source=card['ledger'],
                physical_runs_added=0,model_calls=0,observed_leak_rate=None,
                assumed_captures=card['totals']['fanout']['captures'],routes=by_route,
                totals=count(e[2] for e in all_events),by_camera_and_first_role=strata)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('split',choices=('pilot','transfer'))
    ap.add_argument('--write',action='store_true',help='create a new record, never replace a previous one')
    args = ap.parse_args()
    result = measure(args.split)
    path = HERE/(args.split+'.json')
    if args.write:
        with path.open('xb') as f:
            f.write(encode(result)+b'\n')
    need(pin(read(path))==pin(result),'changed result')
    print(args.split,pin(result),result['totals'])
