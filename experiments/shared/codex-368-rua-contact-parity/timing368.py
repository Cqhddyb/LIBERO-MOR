"""Descriptive readout of the completed host clocks. Not a deadline experiment."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read368 import HERE, ORDER, TIMES, encode, need, read, report

SEAL = 'ac45f37b5d89987795e346dd7947b0b18216f1afc287c73124ec6686d0fc76b2'


def summary():
    doc = read(HERE/'transport.json.gz')
    card = report(doc)
    need(card['seal'] == SEAL and encode(card) == encode(read(HERE/'report.json')), 'unverified panel')
    totals, longer, requests = Counter(), [], set()
    for cell, (role, side) in zip(doc['cells'], ORDER, strict=True):
        totals.update(card['pairs'][role][side]['control_ns'])
        for t, (delivery, readings) in enumerate(zip(cell['delivery'], cell['ns'], strict=True)):
            need(delivery['request_id'] not in requests, 'request identity reused')
            requests.add(delivery['request_id'])
            if readings[0] > 50000000:
                longer.append(dict(role=role, side=side, index=t, ns=dict(zip(TIMES, readings, strict=True))))
    need(totals['wall'] == sum(totals[k] for k in ('acquisition','brain','cerebellum','dispatch','residual')),
         'inconsistent clock breakdown')
    return dict(seal=SEAL, dispatched=len(requests), sum_ns=totals, camera_fraction=totals['camera']/totals['wall'],
                worker_round_trip_ns=totals['brain']+totals['cerebellum'],
                over_one_nominal_period=longer, continuous_pace_measured=False)


if __name__ == '__main__':
    print(json.dumps(summary(),indent=2))
