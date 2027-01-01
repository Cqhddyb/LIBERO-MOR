"""Verify the two execution segments without scoring a partial table or reissuing any query."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import compare452 as a
from compare452 import enc, need, pin, read, valid

PLAN = '922a43e494dc8bcfd484d51c582043901919656ba98cf4775cc59451740f199c'
FIRST = '1f00bf017ca1554fbbc9e970f26256a1bf42d73808a1516df7f374b136e0a058'
CUT = 41


def partition(plan,claimed,units,confirmed):
    need(pin(plan)==PLAN,'not the registered plan')
    ids = [m['key'] for m in plan['registration']]
    need(len(set(ids))==len(ids)==128 and all(valid(k) for k in ids),'not distinct')
    for channel in (claimed,units,confirmed):
        need(len(channel)==CUT and set(channel)==set(ids[:CUT]),'gap, repeated, unsettled or extra attempt')
    return ids[CUT:]


def boundary(data,receipts,claimed,units,issuer):
    plan,_,jobs,_,_ = data
    need(len(receipts)==CUT and valid(issuer) and pin(read(HERE/'release.json'))==FIRST,'wrong frontier')
    fixture = read(HERE/'gate.json')
    need(a.small.qualify(fixture)==plan['expected_gate'],'changed worker')
    verified = []
    for (j,old),turn in zip(jobs[:CUT],receipts,strict=True):
        a.checked(j,old,turn,fixture)
        verified.append(a.manifest_item(turn)['key'])
    remaining = partition(plan,claimed,units,verified)
    return dict(first=FIRST,plan=PLAN,count=CUT,closed_prefix=pin(receipts),
                spent=pin(verified),issuer=issuer,remaining=remaining)


def verify(data,receipts):
    record = read(HERE/'frontier.json')
    ids = [m['key'] for m in data[0]['registration']]
    # Public projections check identities and the frozen split, not private storage or process history.
    expected = boundary(data,receipts[:CUT],ids[:CUT],ids[:CUT],record['issuer'])
    need(enc(expected)==enc(record) and len(receipts)==len(ids) and
         [a.manifest_item(t)['key'] for t in receipts]==ids,'mixed prefix, suffix or release')
    ledger,doc = a.result(data,receipts)
    need(enc(ledger)==enc(read(HERE/'ledger.json')) and enc(doc)==enc(read(HERE/'report.json')),'changed report')
    return dict(frontier=pin(record),head=CUT,tail=len(ids)-CUT,report=pin(doc))


if __name__=='__main__':
    print(enc(verify(a.design(),read(HERE/'turns.json'))).decode())
