"""Recount terminal reports using published receipts. --archive also rechecks the actual pixels."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import exam158 as x
from exam158 import f, encode, sha, need, skill, tree
import vla_diag_rua_log_panel as panel

HERE = f.HERE
PILOT = 'd1af172761876ad154bd5b7b36629e4a9295d8d0ad54699a5ecae2749e88d676'
REST = '54a2fdb8ad8f03a6732d41f049f94363f7a0b99f0806b54ce028234b60390741'


def build(rest, images=None):
    need(sha(encode(rest)+b'\n') == REST, 'changed model receipts')
    first = skill.read(HERE/'pilot.json', PILOT)
    gate = x.verify('pilot', first, images)
    need(x.verify('rest', rest, images) == gate, 'model probe drift')
    calls = first['calls'] + rest['calls']
    replies = first['receipts'] + rest['receipts']
    answers = {c['question']:c['answer'] for c in calls}
    need(len(answers) == len(calls) == len({c['packet'] for c in calls}) == 160, 'repeated question or packet')
    report = panel.score(panel.transcript(answers))
    cost = dict(input_tokens=sum(c['input_tokens'] for c in calls), output_tokens=sum(c['tokens'] for c in calls),
                model_ns=sum(c['local_ns'] for c in calls), host_wait_ns=sum(r['wait_ns'] for r in replies))
    controls = {name:panel.score(panel.control(name)) for name in ('DONE','FAILED','match_only')}
    return dict(schema='terminal-tool-log-audit-v1', gate=gate, snapshot=first['gate']['profile']['model'],
                pilot=PILOT, rest=REST, inputs=x.PIN, controls=controls, model=report, cost=cost,
                new_model_calls=len(calls), new_physical_trials=0)


def check(archive=None):
    raw = gzip.decompress((HERE/'rest.json.gz').read_bytes())
    doc = json.loads(raw, object_pairs_hook=tree.strict_object)
    need(raw == encode(doc)+b'\n', 'noncanonical model evidence')
    result = build(doc, None if archive is None else tree.read_images(x.e.bank(),archive))
    need(encode(result)+b'\n' == skill.raw(HERE/'card.json'), 'changed terminal report card')
    return result


def display(card):
    print('158 | 8B, fixed endpoints, displayed tool names crossed', end=' | ')
    panel.display(card['model'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path)
    card = check(ap.parse_args().archive)
    print(sha(encode(card)+b'\n'))
    display(card)
