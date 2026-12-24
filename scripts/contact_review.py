"""Build a stand-alone blinded contact reader, or score a completed human export."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


def summarize(key):
    if len(key) != 40 or len({r['selection'] for r in key.values()}) != len(key):
        raise ValueError('Expected 40 distinct preselected rows')
    if not all(r['handover_match'] and r['score_match'] and r['terminal_state_exact'] for r in key.values()):
        raise ValueError('Replay failure')
    paired = [r for r in key.values() if r['first'] and r['first_lift']]
    return dict(suites=Counter(r['suite'] for r in key.values()), replay=len(key),
                recorded_contact_match=sum(r['exact'] for r in key.values()),
                paired=len(paired), same_instance=sum(r['first'][0] == [r['first_lift'][0]] for r in paired),
                neither=sum(not r['first'] and not r['first_lift'] for r in key.values()),
                selection_set_sha256=sha256('\n'.join(sorted(r['selection'] for r in key.values())).encode()).hexdigest(),
                human_review='pending', missing_not_counted_as_lift_match=True)


def score(key, tracks, response):
    if set(key) != set(response) or set(key) != set(tracks):
        raise ValueError('Missing or unexpected case')
    uncertain, conflicts, matched = [], [], []
    for case, r in key.items():
        x = response[case]
        if x['name'] == '?':
            uncertain.append(case)
            continue
        if x['name'] == '-':
            read = [None, None]
        else:
            if x['name'] not in tracks[case] or type(x['step']) is not int or not 3 <= x['step'] <= len(tracks[case][x['name']]['bits']):
                raise ValueError('Invalid contact answer: '+case)
            read = [x['name'], x['step']]
        (matched if read == r['recorded'] else conflicts).append(case)
    return dict(total=len(key), scorable=len(key)-len(uncertain), exact=len(matched),
                disagreement=conflicts, uncertain=uncertain)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_dir', type=Path)
    p.add_argument('--score', type=Path)
    args = p.parse_args()
    data = args.private_dir
    tracks, key = [json.loads((data/(x+'.json')).read_bytes()) for x in ('tracks', 'key')]
    if args.score:
        print(json.dumps(score(key, tracks, json.loads(args.score.read_bytes())), indent=2))
        return
    template = Path(__file__).with_name('contact_review.html').read_text(encoding='utf-8')
    payload = json.dumps(tracks, separators=(',', ':'), sort_keys=True).replace('<', r'\u003c')
    (data/'review.html').write_text(template.replace('/*TRACES*/', payload), encoding='utf-8', newline='\n')
    print(json.dumps(summarize(key), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
