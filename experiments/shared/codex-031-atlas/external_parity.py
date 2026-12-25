"""AT09q-r1. Exercise the external host with prior calls, never simulate or request inference."""
import json

from bank_audit import HERE, encode, sha, need
import vla_diag_atlas_rua_tree as tree
from vla_diag_atlas_practice_card import verified, n, pg, ablation


def rebuild():
    source=verified('rua_practice.json',n.PRACTICE,pg.report)
    actual=verified('note_exam.json',ablation.SOURCE,n.report)
    policy=sha(encode([source['check']['info'],source['worker']]))
    requests=[a['request'] for r in source['rows'] for a in r['attempts']]
    study,notes=tree.practice(policy,tree.Ledger(saved=requests))
    tree.verify(study)
    pin=sha(encode(study)+b'\n')
    need([r['attempts'] for r in study['rows']]==[r['attempts'] for r in source['rows']] and
         study['charged_ticks']==source['summary']['equivalent_ticks'],'practice divergence')
    # The external host names evidence by policy profile rather than the historical worker key.
    need([t.text for t in notes]==[t.text for t,_ in n.frozen()],'different memory content')
    cases,base,_,_=n.schedule()
    calls=[]
    for i in range(len(cases)):
        for k in ('route','declaration'):
            r=base[i][k]
            if r is not None:
                need(not r['reused'],'unexpected reuse')
                calls.append(dict(reply=r['reply'],wait_ns=r['wait_ns']))
        for row in actual['rows'][2*i:2*i+2]:
            calls.extend(row[k]['request'] for k in ('route','declaration') if row[k] is not None)
    exam=tree.examine(policy,tree.Ledger(saved=calls),study,pin)
    tree.verify(exam,study,pin)
    need(encode(exam['arms'])==encode(actual['summary']['arms']),'different scores')
    reads=[t for r in exam['rows'] for t in r['reads']]
    orig=[r[k]['read'] for r in actual['rows'] for k in ('route','declaration') if r[k]]
    need([(v['prompt_sha256'],v['query']) for v in reads]==[(v['prompt_sha256'],v['query']) for v in orig],
         'different note deliveries')
    need(len(requests)==6 and len(calls)==96 and len(reads)==64,'different cost or deliveries')
    need(len({r['reply']['query'] for r in calls+requests})==102,'duplicate request')
    return study,exam


def summary(study,exam):
    return dict(protocol='AT09q-r1-external-ledger-parity',sources=[n.PRACTICE,n.prior.SOURCE,ablation.SOURCE],
                imported_practice=study['usage'],imported_exam=exam['usage'],
                scored_cells=len(exam['rows']),same_text_and_query=sum(len(r['reads']) for r in exam['rows']),
                practice_sha256=sha(encode(study)+b'\n'),exam_sha256=sha(encode(exam)+b'\n'),
                new_inference=0,new_physical_trials=0)


if __name__=='__main__':
    import argparse
    from pathlib import Path
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path,help='Optional fresh directory for CLI verification')
    args=ap.parse_args()
    study,exam=rebuild()
    if args.export:
        args.export.mkdir(mode=0o700)
        for name,record in [('practice',study),('exam',exam)]:pg.save(args.export/(name+'.json'),record)
    print(json.dumps(summary(study,exam),sort_keys=True,indent=2))
