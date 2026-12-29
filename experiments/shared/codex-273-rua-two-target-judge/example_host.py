"""Example host adapter. Replace verdict() with the host's own implementation.

Inputs are fixed public conformance tests, not untrusted submissions or policy inputs.
No label, reference judge or simulator is imported.
"""
import argparse
import hashlib
import json
from pathlib import Path


def verdict(goal,ticks,measurement):
    if ticks!=560:
        return None,None,None
    columns = [measurement['atoms'][x] for x in goal.split('-')]
    contacts = measurement['fingers']
    native = clear = released = supported = True
    for t in range(550,560):
        native &= all(int(seq[t]) & 1 for seq in columns)
        supported &= all(int(seq[t]) & 2 for seq in columns)
        clear &= not any(int(seq[t]) for seq in contacts.values())
        released &= not any(int(contacts[k][t]) for k in ('a','b'))
    peaks = [x[k] for x in measurement['others'].values() for k in ('max_mm','max_deg')]
    minor = measurement['other_union']<3 and max(peaks)<=10.000000001
    return native and clear,native and released and minor,native and released and supported


def reply(batch,callback=verdict):
    rows = []
    for entry in batch['cases']:
        row = entry['case']
        strict,loose,both = callback(row['goal'],row['ticks'],row['measurement'])
        rows.append(dict(ticket=entry['ticket'],strict=strict,tolerant=loose,synchronized=both))
    raw = json.dumps(batch,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    return dict(challenge=hashlib.sha256(raw).hexdigest(),results=rows)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    doc = reply(json.loads(args.input.read_bytes()))
    with args.output.open('x',encoding='utf8',newline='\n') as f:
        json.dump(doc,f,sort_keys=True,separators=(',',':'),allow_nan=False)
        f.write('\n')
