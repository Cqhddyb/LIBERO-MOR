"""Build one result-blind roster and two frozen feedback views of the same eight attempts."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-100-rua-atlas-8b-live'))
import card as parent
from online import encode, live, need, sha, wire, write

PROTOCOL = 'codex-107-rua-frozen-feedback-recovery-v1'
PARENT = 'f8ed1a3f2a582013eac2cd3d3468e46463a571373ab2252f2ce1d147143cf763'
ARMS = ('shown', 'masked')
PIN = 'e59816dce04b5f78773d088cb8b536cd7943582bf247538beab84b25980edba9'


def attempt(row):
    case = next(c for c in parent.PLAN if c.key == row['key'])
    need(case.init == row['init'] == 1, 'exam experience cannot be inherited')
    pick, place, action, answer = live.words(row)
    opening = row['online']['decisions'][2]['opening']
    passed = row['physical']['process']['terminal']['strict']
    need(type(passed) is bool, 'missing practice check')
    fields = [wire.OPTIONS[0][case.item], wire.OPTIONS[1][case.initial], 'SWITCH' if case.switch else 'KEEP',
              pick, place, f'{opening:.3f}', action, answer]
    return ' '.join(fields), 'PASS' if passed else 'FAIL'


def notes(practice):
    need([r['key'] for r in practice] == [c.key for c in parent.PLAN[:8]], 'practice split or ordering')
    lines = [attempt(r) for r in practice]
    header = ('Frozen practice on another layout. Each line: original package, original destination, '
              'user update, pick requested, placement requested, opening after placement attempt, '
              'recovery requested, self-report, independent final task check (? means withheld).')
    versions = {}
    for arm in ARMS:
        text = '\n'.join([header]+[f"{line} {result if arm=='shown' else '?'}" for line,result in lines])
        versions[arm] = dict(text=text, digest=sha(text.encode()))
    return versions


def source():
    report = parent.build(list(parent.PANELS))
    need(sha(encode(report)+b'\n') == PARENT and report == json.loads((parent.HERE/'card.json').read_bytes()),
         'parent card drift')
    panels = []
    for panel in ('development', 'other_starts'):
        raw = (parent.HERE/(panel+'.json.gz')).read_bytes()
        need(sha(raw) == report['sources'][panel]['online_8b'], 'parent records changed')
        panels.append([r['row'] for r in json.loads(gzip.decompress(raw))['records']])
    return panels


def build(practice, exam):
    versions = notes(practice)
    need(len(exam)==32 and {r['init'] for r in exam}=={0,2,3,4}, 'layout contamination')
    schedule = []
    for i in range(0, len(exam), 2):
        # Alternate which protocol goes first, never as a function of a response.
        for arm in ARMS[::1 if (i//2)%2==0 else -1]:
            for j in (i, i+1):
                row = exam[j]
                need(row['key']==parent.PLAN[8+j].key and row['fault'] is bool(j%2), 'case drift')
                pin = versions[arm]['digest']
                key = sha(encode([PROTOCOL,row['key'],pin]))
                ds = row['online']['decisions']
                schedule.append(dict(index=j+8, arm=arm, key=key, parent=row['key'], note=pin,
                                     queries=[d['reply']['query'] for d in ds[:3]],
                                     prefix=row['physical']['prefixes']['240']))
    need(len({c['key'] for c in schedule})==64, 'schedule collision')
    return dict(protocol=PROTOCOL, parent=PARENT, practice=[r['key'] for r in practice], notes=versions, jobs=schedule)


def read_note(arm):
    raw = (HERE/'freeze.json').read_bytes().replace(b'\r\n', b'\n')
    need(sha(raw)==PIN, 'frozen file was modified')
    value = json.loads(raw)['notes'][arm]
    need(sha(value['text'].encode())==value['digest'], 'note content mismatch')
    return value


def checked():
    practice, exam = source()
    doc = build(practice,exam)
    need(sha(encode(doc)+b'\n')==PIN and all(doc['notes'][a]==read_note(a) for a in ARMS), 'registry drift')
    return doc, exam


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze', action='store_true')
    if ap.parse_args().freeze:
        doc = build(*source())
        write(HERE/'freeze.json',doc)
    else:
        doc = checked()[0]
    print(len(doc['jobs']), sha(encode(doc)+b'\n'), doc['notes']['shown'])
