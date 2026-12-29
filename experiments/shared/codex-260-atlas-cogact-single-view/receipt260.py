"""Offline reader for the *single-camera* pilot, with no simulator or execution authority."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_atlas_receipts as base
from vla_diag_atlas_receipts import digest, kit_records, load, pin, require, trial_key

ENTRY = 'a78ee0689d209ea1ed1a35717b81112c058cc06628188733e821f97dadfbad77'
PILOT = '4d9f7b34aef4aaa3ca81898fe29245f6f4458b402f61a39b50e492aa7424c672'
N, H = 560, 16


def roster(folder):
    entry = load((HERE/'entry.json').read_bytes())
    require(pin(entry) == ENTRY and entry['pilot'] == PILOT and entry['horizon'] == H, 'entry changed')
    records = kit_records(folder, PILOT)
    jobs = []
    for i, ((rid, record), item) in enumerate(zip(records.items(), entry['jobs'], strict=True)):
        t = record['task']
        key = trial_key(t, entry['identity'])
        require(item['request'] == rid and key == item['key'] and t['goal'] == ('ap-br', 'ar-bp')[i%2],
                'unregistered request')
        if i%2:
            prev = jobs[-1][0]
            require(t['start_id'] == prev['task']['start_id'] and
                    all(record['expected'][k] == prev['expected'][k] for k in ('seed', 'end', 'trace', 'rgb')),
                    'not the matched start')
        jobs.append((record, dict(slot=i, request=rid, key=key, kit=PILOT)))
    require(len(jobs) == 12 and len({j['key'] for r,j in jobs}) == 12, 'incomplete pilot')
    return jobs


def transport(record, actual, report, actions):
    require(pin(actual) == pin(record['expected']) and set(actual['rgb']) == {'agentview', 'robot0_eye_in_hand'},
            'both original host cameras required')
    require(set(report) == {'wire_views', 'packets', 'actions'} and
            report['wire_views'] == {'agentview': actual['rgb']['agentview']} and
            digest(actions) and report['actions'] == actions and type(report['packets']) is list and
            len(report['packets']) == N//H and all(digest(x) for x in report['packets']), 'front-only transport')


def verify(record, ticket, row):
    require(set(row) == {'ticket', 'transport', 'actual', 'result'} and pin(row['ticket']) == pin(ticket), 'ticket')
    outcome = row['result']
    p = outcome['physical']
    transport(record, row['actual'], row['transport'], p['commands_sha256'])
    require(set(outcome) == {'condition', 'effect', 'key', 'goal', 'physical', 'online', 'replay'} and
            outcome['key'] == ticket['key'] and outcome['goal'] == record['task']['goal'] and
            outcome['condition'] == 'clean' and outcome['effect'] is p['actuation'] is p['pretrigger'] is None and
            digest(p['states_sha256']) and digest(p['end']) and outcome['replay'] == pin(p), 'replay not bound')
    return base.times(outcome['online'], H, base.events(record, p))


def panel(jobs, rows, expected):
    require(digest(expected) and pin(rows) == expected and type(rows) is list and len(rows) == len(jobs) == 12,
            'unverified or partial pilot')
    clocks = [verify(r, j, row) for (r,j), row in zip(jobs, rows, strict=True)]
    return dict(requests=len(rows), calls=sum(c['complete_calls'] for c in clocks),
                ticks=sum(c['ticks'] for c in clocks), receipt=expected, score=None, full_panel=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kit', type=Path)
    parser.add_argument('--receipts', type=Path)
    parser.add_argument('--expected', help='external canonical SHA-256 commitment of the full pilot receipts')
    args = parser.parse_args()
    require((args.receipts is None) == (args.expected is None), 'supply receipts and expected pin together')
    jobs = roster(args.kit)
    result = (panel(jobs, load(args.receipts.read_bytes()), args.expected) if args.receipts is not None else
              dict(keys=pin([t for r,t in jobs]), expected=len(jobs), verified_episodes=0, score=None))
    print(json.dumps(result, sort_keys=True))
