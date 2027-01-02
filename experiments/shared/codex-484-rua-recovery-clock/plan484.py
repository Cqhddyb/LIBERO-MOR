"""The exact complement of the measured 476 / 483 panel. No policy or simulator."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SPARSE = HERE.parent/'codex-483-rua-useful-takeover'
sys.path[:0] = [str(HERE), str(SPARSE)]
import plan483 as old
from plan483 import base, budget, read, digest, save, need, source, canonical, valid, ROOT

PREVIOUS = '767372ceac05da9e0ecaa4f7860d36aab089ae0fb0a4f0aa02477a141e551c47'
MEASURED = 'd3714738c2a75e2ba657953340a814a893619dcf167db42fd54f42972d3dfbfe'
SLOTS = (2, 3, 5, 6)


def prior():
    data = old.original()
    roster = read(SPARSE/'plan.json')
    table = base.parent.ref.read(SPARSE/'physical.json.gz')
    need(digest(roster) == PREVIOUS and old.verify_table(roster, table, data) == MEASURED and
         sorted((0, 8, *old.DELAYS, *SLOTS)) == list(range(9)), 'not the original sparse support')
    return data, roster, table


def history(inputs):
    data, roster, table = inputs
    seen = old.history(data[2])
    extra = {u['motion']['commands'] for u in table['units']}
    need(len(extra) == 96 and seen.isdisjoint(extra) and digest(sorted(seen)) == roster['history'],
         'changed or overlapping previous content')
    return seen | extra


def header(inputs):
    files = (Path(__file__), HERE/'physical484.py', SPARSE/'receive483.py')
    pins = {f.relative_to(ROOT).as_posix():source(f) for f in files}
    return dict(version='carry-recovery-clock-v1', original=old.ORIGINAL, evidence=old.EVIDENCE,
                sparse=PREVIOUS, measured=MEASURED, delays=list(SLOTS), history=digest(sorted(history(inputs))),
                sources={**inputs[1]['sources'], **pins}, host=inputs[1]['host'], views=inputs[1]['views'])


def verify(plan, inputs):
    data, previous, table = inputs
    need(digest(data[0]) == old.ORIGINAL and digest(data[2]) == old.EVIDENCE and digest(previous) == PREVIOUS
         and digest(table) == MEASURED and canonical(plan) == canonical(dict(header(inputs), jobs=plan['jobs'])),
         'changed reference or contract')
    seen = history(inputs)
    for n, (j, d) in enumerate(zip(plan['jobs'], SLOTS*32, strict=True)):
        i = n//4
        a, b = data[0]['jobs'][2*i:2*i+2]
        left, right = a['proof'], b['proof']
        out = j['proof']['delivered']
        proof = dict(fallback=left['delivered'], proposal=right['delivered'], delivered=out,
                     lag=d, first=146+d, remaining=8-d, changed=list(range(146+d, 154)),
                     prefix=left['prefix'], nonplanar=left['nonplanar'], receipt_checked=False)
        need(valid(out) and out not in seen and canonical(j) == canonical(old.job(i, a, proof)),
             'reissue or wrong point/slot')
        seen.add(out)
    keys = set(base.keys(plan))
    need(len(keys) == 385 and keys.isdisjoint(base.keys(previous)+base.keys(data[0])), 'identity conflict')


def check_table(plan, table, inputs):
    verify(plan, inputs)
    need(set(table) == {'plan', 'units'} and table['plan'] == digest(plan), 'different roster')
    for j, u in zip(plan['jobs'], table['units'], strict=True):
        old.match(j, u, inputs[0])
    return digest(table)
