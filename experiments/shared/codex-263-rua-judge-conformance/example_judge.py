"""Example external host adapter for frozen, trusted conformance fixtures only.

No import of the reference judge, archive, labels or simulator. Replace verdict()
with a call into your evaluator. This is not an agent or an evidence verifier.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def verdict(row):
    if row['ticks'] != row['horizon']:
        return None, None, None
    goal = row['final']
    last = row['end']
    readings = [int(c) for c in last['windows'][goal]]
    maintained = sum(code & 1 for code in readings) == 10
    supported = sum(readings) == 30
    clear = sum(last['finger_ticks'].values()) == 0
    released = last['finger_ticks'][goal[0]] == 0
    peaks = [body[k] for body in last['others'].values() for k in ('max_mm','max_deg')]
    low = last['other_union'] < 3 and max(peaks) <= 10.000000001
    return maintained and clear, maintained and released and low, supported


def evaluate(challenge, callback=verdict):
    results = []
    for item in challenge['cases']:
        strict, tolerant, supported = callback(item['case'])
        results.append(dict(ticket=item['ticket'], strict=strict, tolerant=tolerant, supported=supported))
    raw = json.dumps(challenge, sort_keys=True, separators=(',',':'), allow_nan=False).encode()
    return dict(challenge=sha256(raw).hexdigest(), results=results)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    p.add_argument('output',type=Path)
    args = p.parse_args()
    response = evaluate(json.loads(args.input.read_bytes()))
    with args.output.open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(response,stream,sort_keys=True,separators=(',',':'),allow_nan=False)
        stream.write('\n')
