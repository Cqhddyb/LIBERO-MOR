"""Construct masked inputs, retaining the key separately until predictions are committed."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'codex-004'
sys.path.insert(0, str(BASE))
from verify import key, read, write

CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
CHOICES = {'normal': 'ABAB', 'fixed_A': 'AAAA', 'fixed_slot': 'AABB', 'original_slot': 'ABBA'}
FAULTS = ('open', 'height', 'both', 'loss_after_lift')
# Disable only the specified fault, leaving the other one as-is.
REPAIR = {'open': ('normal', 'open', 'normal'), 'height': ('height', 'normal', 'normal'),
          'both': ('height', 'open', 'normal')}


def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + '\n').encode('utf-8')


def bank(raw):
    clean = {key(r): r for r in read(BASE / 'rollouts.csv')
             if r['split'] == 'diagnostic' and r['init_index'] == '0'}
    cases = {}
    injected = {(key(r), r['kind']): r for r in raw}
    assert len(clean) == 16 and len(injected) == len(raw) == 64
    for task in sorted({k[0] for k in clean}):
        for kind in (*CHOICES, *FAULTS):
            events = []
            for j, cell in enumerate(CELLS):
                k = task, 0, cell
                if kind in CHOICES:
                    cmd = CHOICES[kind][j]
                    r = clean[task, 0, cell[:-1] + cmd]
                    # No unobserved stability is inferred for the alternative object.
                    if cmd != cell[-1]:
                        assert not r['first_other_in']
                    ok = cmd == cell[-1] and r['status'] == 'pass'
                else:
                    r = injected[k, kind]
                    ok = r['status'] == 'pass'
                assert r['handover_hash'] == clean[k]['handover_hash']
                events.append(({'none': '-', 'other': 'X'}.get(r['first_grasp'], r['first_grasp']),
                               str(int(bool(r['lifted']))), str(int(bool(r['carried']))), str(int(ok))))
            cases[task, kind] = dict(zip(('first', 'lift', 'carry', 'success'), map(''.join, zip(*events))))
    for (task, kind), r in cases.items():
        r['rescue'] = ([cases[task, b]['success'] for b in REPAIR[kind]]
                       if r['first'] == '----' and kind in REPAIR else [])
    return cases


def generate(directory, sealed):
    rows = [r for file in sorted(directory.glob('*.csv')) for r in read(file)]
    cases = bank(rows)
    ids = {secrets.token_hex(12): list(k) for k in cases}
    assert len(ids) == 32
    anonymous = {k: cases[tuple(v)] for k, v in ids.items()}
    sealed.mkdir(exist_ok=False)
    (sealed / 'key.json').write_bytes(encode(ids))
    write(sealed / 'injected.csv', rows)
    (HERE / 'evidence.json').write_bytes(encode(anonymous))
    record = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (sealed / 'key.json', sealed / 'injected.csv')}
    (HERE / 'commitment.json').write_bytes(encode(record))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('directory', type=Path)
    p.add_argument('sealed', type=Path)
    args = p.parse_args()
    generate(args.directory, args.sealed)
