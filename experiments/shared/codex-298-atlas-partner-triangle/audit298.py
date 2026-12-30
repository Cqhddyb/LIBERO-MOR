"""Recount the partner graph from previously verified four-workspace controls."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from plan298 import task, inputs, parse, digest, PROFILES, need, bank

PLAN = 'e2f7df5a1e423a2c508dba464daf62acd36c7521f5694947131dc2e4d0ebec87'


def report(folder):
    regs = inputs(folder)
    graph = parse(HERE/'plan.json')
    need(digest(graph) == PLAN == digest(task.freeze(regs, PROFILES)), 'wrong graph')
    data = [[parse(folder/f'{name}{i}-results.json') for i in range(2)] for name in ('left','right')]
    out = task.grade(regs, PROFILES, data, PLAN)
    return out, regs, data


def display(out):
    for label, summary in zip(('TBD-VLA','MolmoAct2','intersection'), [*out['policies'],out['common']], strict=True):
        print(label,'lost',summary['lost_by_end'],'strict w/o grip',summary['strict_without_target_grip'])
        for metric, v in summary['metrics'].items():
            print(metric, v['passed'], v['directions_per_edge'], v['bidirectional_edges_per_triple'],
                  v['fixed_slot'], v['changed_slot'], v['complete_quartets'], v['anchor_cover'])
    print('digest',digest(out))


if __name__ == '__main__':
    card, regs, data = report(Path(sys.argv[1]))
    from recount298 import independent
    independent(regs, data, card)
    if sys.argv[2:] == ['--write']:
        with (HERE/'card.json').open('xb') as f:
            f.write(bank.canonical(card).encode()+b'\n')
    need(digest(card) == digest(parse(HERE/'card.json')), 'changed report')
    display(card)
