"""Bind the existing four clean control bundles without consulting their outcomes."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2]/'scripts'), str(HERE.parent/'codex-250-rua-target-transfer')]
import vla_diag_atlas_partner_triangle as task
from vla_diag_atlas_partner_triangle import bank, digest, need, parse
from plan250 import PINS, PROFILES


def inputs(folder):
    return [[(parse(folder/f'{name}{i}-plan.json'), pin) for i, pin in enumerate(pins)]
            for name, pins in zip(('left', 'right'), PINS, strict=True)]


def build(folder):
    result = task.freeze(inputs(folder), PROFILES)
    need(result['candidates'] == 165, 'different census')
    return result


if __name__ == '__main__':
    plan = build(Path(sys.argv[1]))
    if sys.argv[2:] == ['--write']:
        with (HERE/'plan.json').open('xb') as f:
            f.write(bank.canonical(plan).encode()+b'\n')
    need(plan == parse(HERE/'plan.json'), 'different inputs')
    print(digest(plan), plan['count'])
    print('excluded', len(plan['excluded']), task.Counter(tuple(k['reasons']) for k in plan['excluded']))
    for g in plan['levels']:
        print(g['room'], g['layout'], g['receiver'], len(g['edges']), len(g['triples']))
