"""Post-hoc, read-only description of the frozen 39 agent pairs (not a new run)."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path

from audit_rua import CORE, HERE, TRACKS, require, select, sha, summarize
from qwen_tool import PROMPT


def describe(ledger, root):
    example = PROMPT.split('Format example for an approach: ')[1].splitlines()[0]
    require(sha(PROMPT.encode()) == ledger['agent']['prompt_sha256'], 'Prompt drift')
    paired = {}
    tracks = {}
    for track in TRACKS:
        responses, first, grips = Counter(), Counter(), Counter()
        repeated_inputs = matches = 0
        for r in ledger['rows']:
            if r['track'] != track:
                continue
            uid = r['episode_id']
            raw = (root / uid / f'{track}.calls.json').read_bytes()
            require(sha(raw) == r['calls_sha256'], 'Private log digest')
            calls = json.loads(raw)
            require(len(calls) == r['counts']['accepted_moves'] > 0, 'Expected only accepted MOVE calls')
            paired.setdefault(uid, {})[track] = (calls[0]['input_sha256'], calls[0]['text'])
            repeated_inputs += int(len({c['input_sha256'] for c in calls}) != len(calls))
            for i, call in enumerate(calls):
                op, dx, dy, dz, yaw, grip = call['text'].split()
                require(call['status'] == 'accepted' and op == 'MOVE' and grip in ('OPEN', 'CLOSE'), 'Protocol')
                cmd = (Decimal(dx), Decimal(dy), Decimal(dz), int(yaw), grip)
                grips[grip] += 1
                responses[cmd] += 1
                if not i:
                    first[cmd] += 1
                matches += int(call['text'] == example)
        tracks[track] = dict(open_calls=grips['OPEN'], close_calls=grips['CLOSE'],
                             distinct_numeric_commands=len(responses), calls_per_command=sorted(responses.values()),
                             first_calls_per_command=sorted(first.values()), exact_prompt_example=matches,
                             episodes_with_repeated_input_hash=repeated_inputs)
    return dict(post_hoc=True, plan=ledger['plan'], tracks=tracks, pairs=len(paired),
                matched_first_payload_and_response=sum(x[TRACKS[0]] == x[TRACKS[1]] for x in paired.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--private', type=Path, required=True)
    parser.add_argument('--public', type=Path, default=HERE)
    args = parser.parse_args()
    ledger = json.loads((args.public / 'pairs.json').read_bytes())
    episodes = select(json.loads((CORE / 'manifest_vla_diag_core_v1.json').read_bytes()), False)
    agent = json.loads((HERE / 'smoke.json').read_bytes())['agent']
    summary = summarize(ledger, episodes, agent)
    summary['ledger_sha256'] = sha((json.dumps(ledger, sort_keys=True, separators=(',', ':'))+'\n').encode())
    require(summary == json.loads((args.public / 'summary.json').read_bytes()), 'Public summary')
    result = describe(ledger, args.private)
    result['ledger_sha256'] = summary['ledger_sha256']
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
