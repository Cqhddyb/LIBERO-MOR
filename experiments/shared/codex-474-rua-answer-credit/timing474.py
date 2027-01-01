"""Independently rebuild clocks from complete 443/444/452 answer receipts. No inference."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SMALL = HERE.parent/'codex-452-rua-paired-release'
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(SMALL)]
import vla_diag_rua_answer_credit as cli
import frontier452 as front
from frontier452 import a, pin, read, need, enc

SMALL_REPORT = 'b6f71e56730833df435911746ba2d25ceff0508a9bbec418253955ed47cfc4a3'


def timed(ledger,turns):
    clocks = {t['header']:dict(generation_ns=t['ns'],roundtrip_ns=t['wait_ns']) for t in turns}
    need(len(turns)==len(clocks)==128 and all(ledger['answers'][t['header']] is t['value'] for t in turns),
         'missing question or mismatched answer')
    ref = pin(ledger)
    receipt = dict(panel=a.PANEL,actor=ledger['actor'],ledger=ref,timings=clocks)
    return cli.score(ledger['actor'],ledger,ref,receipt,pin(receipt))


def example():
    data = a.design()
    small = read(SMALL/'turns.json')
    proof = front.verify(data,small)
    need(proof['report']==SMALL_REPORT and a.PANEL==cli.PANEL, 'different answer source')
    left = timed(read(SMALL/'ledger.json'),small)
    large = [t for j,t in data[2]]
    right = timed(read(a.CROSS/'ledger.json'),large)
    live = {(r['start'],r['role'],r['end']):r for r in read(a.v.LIVE/'report.json')['rows']}
    reference = {t['header']:t for t in large}
    for key,r in cli.aligned(data[1],data[4]):
        if r['wording']=='original':
            t = reference[key]
            base = live[r['start'],r['role'],r['handoff']]
            need((t['ns'],t['wait_ns'],r['hold'])==(base['model_ns'],base['roundtrip_ns'],base['hold']),
                 'wrong live question or clock')
    for report in (left,right):
        need(len(report['rows'])==64 and report['response_deadline_ns']==1_950_000_000, 'wrong sample')
    return dict(panel=a.PANEL,frontier=proof,reference_8b=a.REFERENCE,
                sources={'2B':dict(original='offline',reversed='offline'),
                         '8B':dict(original='live',reversed='offline')},
                cases={'2B':left,'8B':right},new_physical_trials=0,new_model_requests=0)


if __name__=='__main__':
    data = example()
    need(enc(data)==enc(read(HERE/'clocks.json')), 'summary changed')
    print(pin(data))
    for name,card in data['cases'].items():
        print(name,card['overall'])
        for h,group in card['groups'].items():
            for k,values in group.items():
                print(h,k,values['correct'],values['status'],values['first_miss'])
