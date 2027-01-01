"""Standard-library check of one original attempt and one non-result, never a pilot score."""
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence446 as e
from evidence446 import a, pilot, need, digest, canonical

FILE = a.HERE/'original-two.json.gz'
SEAL = '4cac6a12f93d07975b21504b375c90a2f04348f9a8048ef9c22ba4f5555689a2'


def recount(data, doc):
    need(set(doc) == {'interrupted','verified'} and doc['interrupted'] == pilot.checkpoint(data), 'wrong interruption')
    cat, plan = data
    j = pilot.remaining(plan,'molmo')[0]
    u = e.archival(doc['verified'])
    need(digest(u) == SEAL, 'changed full-table proof')
    row = a.grade(cat['starts'][j['index']],j,plan['profiles']['molmo']['horizon'],e.compact(u))
    row.pop('handbacks')  # This is a native policy, not a delegation.
    row['clock'].update(wall_minus_sim_ns=row['clock']['wall_ns']-row['clock']['sim_ns'],
                        wait_minus_worker_ns=row['clock']['wait_ns']-row['clock']['worker_ns'])
    return dict(model='MolmoAct2',protocol=a.PROTOCOL,interrupted=doc['interrupted'],verified=row,
                intended_pilot_cells=8,paired_score=None,qualified=False)


def check():
    raw = gzip.decompress(FILE.read_bytes())
    doc = json.loads(raw)
    need(raw == (canonical(doc)+'\n').encode('ascii'), 'noncanonical data')
    return recount(a.design(),doc)


if __name__ == '__main__':
    result = check()
    print(canonical(result))
    print(digest(result))
