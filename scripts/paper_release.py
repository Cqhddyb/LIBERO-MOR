"""Pinned repository inputs and anonymous, deterministic paper data projections."""
from __future__ import annotations

import ast
import csv
from io import StringIO
import json
from pathlib import Path
import re

import paper_replay as pr
from paper_tables import render

ROOT = Path(__file__).resolve().parents[1]


def read(root, name):
    p = root/name
    pr.require(p.resolve().is_relative_to(root.resolve()) and not p.is_symlink(), 'source path: '+name)
    return p.read_bytes().replace(b'\r\n', b'\n')


def project(name, raw):
    if name == 'tool.txt':
        prompt = next(ast.literal_eval(n.value) for n in ast.parse(raw).body if isinstance(n, ast.Assign)
                      and getattr(n.targets[0], 'id', None) == 'PROMPT')
        return (prompt+'\n').encode()
    if name == 'example.csv':
        cols = ('task_id', 'init', 'cell', 'e0_first_grasp', 'e0_strict')
        out = StringIO()
        w = csv.DictWriter(out, cols, extrasaction='ignore', lineterminator='\n')
        w.writeheader()
        w.writerows(pr.rows(raw))
        return out.getvalue().encode()
    if name.startswith('diagnostic_card_'):
        card = json.loads(raw)
        h = card.pop('card_sha256')
        pr.require(h == pr.digest(json.dumps(card, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()),
                   'invalid card: '+name)
        prov = card['provenance']
        card['provenance'] = {k: prov[k] for k in ('cpu_subprocess_replays_passed', 'cpu_subprocess_replays_total',
                              'manifest_vla_diag_core_v1_sha256', 'gate03_passed', 'pace_cpu_terminal_state_exact') if k in prov}
        return pr.encoded(card)
    if name in ('pairs.json', 'commands.json'):
        data = json.loads(raw)
        data.pop('plan')
        data.pop('ledger_sha256', None)
        return pr.encoded(data)
    return raw


def assemble(root=ROOT, *, write_tex=False):
    pins = json.loads(read(root, 'paper/evidence/sources.json'))
    files, original = {}, {}
    for name, pin in pins.items():
        pr.require(re.fullmatch(r'[a-z0-9_]+\.(json|csv|md|py|txt)', name) and
                   re.fullmatch(r'[a-f0-9]{40}', pin['commit']), 'invalid pin: '+name)
        raw = read(root, pin['source'])
        pr.require(pr.digest(raw) == pin['sha256'], 'pinned source changed: '+name)
        original[name] = raw
        files[name] = project(name, raw)
    pr.require(pr.digest(original['pairs.json']) == json.loads(original['commands.json'])['ledger_sha256'], 'tool ledger')
    ledger = json.loads(files['ledger.json'])['models']
    for mid in pr.MODELS:
        pr.require(ledger[mid]['card_sha256'] == json.loads(original['diagnostic_card_'+mid+'.json'])['card_sha256'], mid)
    result = pr.reconstruct(files)
    tex = render(result)
    for name, b in tex.items():
        if write_tex:
            (root/name).parent.mkdir(exist_ok=True, parents=True)
            (root/name).write_bytes(b)
        pr.require(read(root, name) == b, 'manuscript fragment mismatch: '+name)
    main = read(root, 'paper/main.tex')
    bib = read(root, 'paper/references.bib')
    for k in tex:
        tag = Path(k).stem
        pr.require(('generated/'+tag+'}').encode() in main or ('\\tabrows{'+tag+'}').encode() in main, 'unreferenced '+k)
    for ref in re.findall(rb'\\res\{([a-zA-Z]+)\}', main):
        pr.require(b'result'+ref+b'\\endcsname' in tex['paper/generated/scalars.tex'], 'unbound scalar: '+str(ref))
    cited = set(b','.join(re.findall(rb'\\cite[pt]?\{([^}]+)\}', main)).split(b','))
    pr.require(cited == set(re.findall(rb'@article\{(\w+),', bib)), 'bibliography mismatch')
    claims = pr.bindings(files, {**tex, 'paper/main.tex': main, 'paper/references.bib': bib})
    return pins, files, result, tex, claims
