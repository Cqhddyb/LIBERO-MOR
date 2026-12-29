"""Bind each new transmitted command to exactly one rebuilt branch and one feedback control."""
from __future__ import annotations

from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-142-rua-command-fidelity'))
import card142 as old
from card142 import ARMS, b, encode, need, run, sha, skill
from vla_diag_rua_feedback import compare_wires, paired

PROOF = '2f5999e0eb031eb0dc6c9bff1ad0ff9da6eade2b7902f5f1ff29a7f23167424f'
GROUPS = '0deeea44b57c724784f252c9555aebdb30f1d20955fcf0247520a647b50bc786'
SCHEMA = 'fixed-servo-feedback-269-v1'


def pin(doc):
    return sha(encode(doc))


@lru_cache(None)
def controls():
    need(old.check()['ledger'] == GROUPS, 'feedback controls changed')
    rest = json.loads(gzip.decompress((old.HERE / 'groups.json.gz').read_bytes()))
    pilot = old.pilots()
    return {m: pilot[m] + [v for batch in rest[m] for v in batch] for m in ARMS}


def physical_key(i, command):
    job = b.reference()[0][i]
    return pin(dict(scene=skill.SCENE.id, layout=job['init'], ticks=280, applied=command))


def build(proof):
    rows, seen = [], set()
    jobs = b.reference()[0]
    live = controls()
    need(len(proof) == 160 and pin(proof) == PROOF, 'changed original command readback')
    for i in range(80):
        for item in (run.original(i), *(live[m][i]['physical'] for m in ARMS)):
            seen.add(physical_key(i, item['applied']))
    need(len(seen) == 240, 'repeated historical motion')
    for n, record in enumerate(proof):
        i, side = divmod(n, 2)
        m = ARMS[side]
        j, ref, active = jobs[i], run.original(i), live[m][i]
        need(record['i'] == i and record['mode'] == m and active['label'] == run.label(i, m)
             and all(re.fullmatch('[0-9a-f]{64}', record[k]) for k in ('applied', 'requested'))
             and (record['applied'] != record['requested']) == j['fault']
             and 1 <= record['residual']['first'] < record['first_servo'] <= record['first_wire'] <= 280,
             'incorrect source, order or first difference')
        key = physical_key(i, record['applied'])
        need(key not in seen, 'same layout and applied tape already measured')
        seen.add(key)
        rows.append(dict(key=key, branch=j['key'], reference=pin(ref), feedback=pin(active), proof=record))
    return dict(schema=SCHEMA, originals=b.LEDGER, active=GROUPS, readback=PROOF, rows=rows)


@lru_cache(None)
def locked():
    raw = gzip.decompress((HERE / 'plan.json.gz').read_bytes())
    plan = json.loads(raw)
    need(raw == encode(build([r['proof'] for r in plan['rows']])) + b'\n', 'roster mismatch')
    return plan['rows'], pin(plan)


def dump(path, doc):
    with path.open('xb') as out:
        out.write(gzip.compress(encode(doc) + b'\n', mtime=0))


if __name__ == '__main__':
    if sys.argv[1:]:
        need(len(sys.argv) == 3 and sys.argv[1] == '--freeze', 'expected --freeze READBACK')
        dump(HERE / 'plan.json.gz', build(json.loads(Path(sys.argv[2]).read_bytes())))
    rows, stamp = locked()
    print(stamp, len(rows), pin([r['key'] for r in rows[:8]]), pin([r['key'] for r in rows[8:]]))
