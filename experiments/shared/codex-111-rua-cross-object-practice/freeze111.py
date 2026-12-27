"""Freeze practice by object. Neither selection nor scheduling reads any Exam answer."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent/'codex-107-rua-frozen-feedback-recovery'
sys.path.insert(0, str(PREVIOUS))
import freeze107 as source
from freeze107 import encode, live, need, parent, sha, wire, write

PROTOCOL = 'codex-111-rua-cross-object-practice-v1'
PIN = '8acb7366d8a846cea057b0e72a049f7af26a6def7bd11c5c253e3ee0f57720f4'
CONDITIONS = ('same_shown', 'other_masked', 'other_shown', 'same_masked')


def notes(practice):
    need([r['key'] for r in practice] == [c.key for c in parent.PLAN[8:16]] and
         all(r['init'] == 0 for r in practice), 'only the entire first practice layout')
    header = ('Frozen practice on another layout. Each line: original package, original destination, '
              'user update, pick requested, placement requested, opening after placement attempt, '
              'recovery requested, self-report, independent final task check (? means withheld).')
    versions = {}
    for item in (0, 1):
        lines, keys, checks = [], [], []
        for case, row in zip(parent.PLAN[8:16], practice, strict=True):
            if case.item != item:
                continue
            pick, place, action, answer = live.words(row)
            opening = row['online']['decisions'][2]['opening']
            passed = row['physical']['process']['terminal']['strict']
            need(type(passed) is bool and case.fault is row['fault'], 'missing practice outcome')
            checks.append((case.fault, action, passed))
            fields = [wire.OPTIONS[0][case.item], wire.OPTIONS[1][case.initial], 'SWITCH' if case.switch else 'KEEP',
                      pick, place, f'{opening:.3f}', action, answer]
            lines.append((' '.join(fields), 'PASS' if passed else 'FAIL'))
            keys.append(row['key'])
        need(len(keys) == 4 and checks.count((True, 'RETRY', True)) == checks.count((True, 'RETRACT', False)) == 1,
             'unbalanced practice source')
        for feedback in ('shown', 'masked'):
            text = '\n'.join([header] + [f"{line} {result if feedback == 'shown' else '?'}" for line, result in lines])
            versions[f'{item}_{feedback}'] = dict(source=keys, text=text, digest=sha(text.encode()))
    return versions


def build(rows):
    need(len(rows) == 32, 'unexpected parent roster')
    versions = notes(rows[:8])
    jobs = []
    for i in range(8, 32, 2):
        shift = (i//2) % 4
        for condition in CONDITIONS[shift:] + CONDITIONS[:shift]:
            channel, feedback = condition.split('_')
            for j in (i, i+1):
                row = rows[j]
                case = parent.PLAN[j+8]
                need(row['key'] == case.key and case.init == row['init'] in (2, 3, 4) and
                     case.fault is row['fault'] is bool(j % 2), 'wrong exam assignment')
                item = case.item if channel == 'same' else 1-case.item
                arm = f'{item}_{feedback}'
                pin = versions[arm]['digest']
                ds = row['online']['decisions']
                jobs.append(dict(index=j+8, condition=condition, arm=arm, parent=row['key'], note=pin,
                                 key=sha(encode([PROTOCOL, row['key'], pin])),
                                 queries=[d['reply']['query'] for d in ds[:3]], prefix=row['physical']['prefixes']['240']))
    need(len({j['key'] for j in jobs}) == len({(j['parent'], j['note']) for j in jobs}) == 96, 'duplicate job')
    return dict(protocol=PROTOCOL, parent=source.PARENT, practice=[r['key'] for r in rows[:8]], notes=versions, jobs=jobs)


def read_note(arm):
    raw = (HERE/'freeze.json').read_bytes().replace(b'\r\n', b'\n')
    need(sha(raw) == PIN, 'unregistered practice')
    value = json.loads(raw)['notes'][arm]
    need(sha(value['text'].encode()) == value['digest'], 'changed content')
    # Public Note contains neither the source keys nor the kind of exposure.
    return {k: value[k] for k in ('text', 'digest')}


def checked():
    rows = source.source()[1]
    doc = build(rows)
    need(sha(encode(doc)+b'\n') == PIN and all(read_note(a)['digest'] == n['digest'] for a, n in doc['notes'].items()),
         'registry drift')
    return doc, rows  # parent indices 8..39; dispatch admits only 16..39


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze', action='store_true')
    if ap.parse_args().freeze:
        doc = build(source.source()[1])
        write(HERE/'freeze.json', doc)
    else:
        doc = checked()[0]
    print(len(doc['jobs']), sha(encode(doc)+b'\n'))
