"""Round-trip the measured controls through the external, grade-agnostic ledger schema."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import portable494 as api
import read494 as measured
from read494 import digest, need, act, tx, base, HERE, MODES, GRADES


def export(doc,mode,grade):
    need(mode in MODES and grade in GRADES,'unsupported panel')
    reference,_,before = tx.live.clock.reg.old.original()
    jobs = act.read(HERE/'plan.json')['jobs']
    after = base.parent.ref.read(HERE/'evidence.json.gz')
    name = lambda row: 's%d-r%d'%(row['index'],row['role'])
    spec = dict(schema=api.VERSION,judge=digest([act.source(Path(act.task.__file__)),grade]),
                requests=[name(row) for row in doc['rows'][::2]],doses=['2','9'],candidate=mode)
    ledger = []
    for n,row in enumerate(doc['rows']):
        for b,choice in enumerate(api.OPTIONS):
            old = 2*n+b
            new = 6*n+MODES.index(mode)*2+b
            # The unchanged 145+ suffix was checked against 476 at private admission, not
            # reconstructed from public hashes. All three adapter receipts must agree.
            suffix = jobs[new]['proof']['suffix']
            need(all(jobs[6*n+2*m+b]['proof']['suffix']==suffix for m in range(3)), 'suffix mismatch')
            for k,data,job,idx in [('native',before,reference['jobs'][old],old),(mode,after,jobs[new],new)]:
                u = data['units'][idx]
                need(job['proof']['delivered']==u['motion']['commands'] and job['patch'] is bool(b), 'wrong branch')
                ledger.append(dict(request=name(row),dose=str(row['lost']),mode=k,choice=choice,judge=spec['judge'],
                                   pre=digest([job['start'],u['motion']['signals'][:125]]),handoff=u['prefix_states'],
                                   suffix=suffix,execution=job['key'],passed=row[k]['branches'][b][grade]))
    need(api.validated(spec,ledger)==doc['modes'][mode][grade],'external recount disagrees')
    return spec,ledger


if __name__=='__main__':
    doc = measured.example()
    for mode in MODES:
        for grade in GRADES:
            spec,ledger = export(doc,mode,grade)
            print(mode,grade,len(ledger),digest([spec,ledger]))
