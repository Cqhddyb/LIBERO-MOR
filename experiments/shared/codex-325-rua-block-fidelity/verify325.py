"""Reproduce the signed host card byte for byte, including the order of floating point additions."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit325 as original
from audit325 import HERE, need, read, pin

PLAN = 'feda0139f7fe8ef9c94931fb46da6d1565b388a222ba6add484a2a20a9818e1c'
LEDGER = 'e417ee5320c23857e7719e2ffc8bd328e5e63616b205fa85ce979617c5e0e029'
HOST = '23ea4345232ceba0fc8c486949bcbbeebd5e5b59b2d2dbe4a484be3345ccb7ae'


def ordered(values):
    # The pinned 3.10 host used one addition per block in roster order. Never round a stored scalar.
    x = 0.0
    for value in values:
        need(type(value) is float and value>=0,'bad block error')
        x += value
    return x


def verify(plan,rows,host):
    need(pin(plan)==PLAN and pin(rows)==LEDGER and pin(host)==HOST,'wrong plan, physical receipts or host card')
    report = original.check(plan,rows)
    for mode in ('q127','q7'):
        for k,code in enumerate(('10','01')):
            parts = [a['error'][k]['squared'] for a in plan['assignments'] if (a['mode'],a['code'])==(mode,code)]
            block = report['results'][mode]['errors'][code]
            need(len(parts)==block['blocks']==32 and pin(sum(parts))==pin(block['squared']),
                 'unexpected native accumulation')
            block['squared'] = ordered(parts)
    need(pin(report)==HOST,'host card does not reproduce exactly')
    return report


if __name__=='__main__':
    need(not sys.argv[1:],'no arguments expected')
    result = verify(read(HERE/'plan.json.gz'),read(HERE/'receipts.json.gz'),read(HERE/'card.json'))
    print(pin(result),result['ledger'],result['new_episodes'])
