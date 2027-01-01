"""Freeze opposite proposals on the verified images and two measured branches per point."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
sys.path[:0] = [str(S/'codex-454-rua-rgb-tool'), str(S.parents[1]/'scripts')]
import audit454 as tool
import score454 as prev
import vla_diag_rua_skill_veto as veto
from audit454 import prior, v, src, pin, sha, enc, need, read, save, valid

ORIGIN = '7e0e360ba235cd4a98fd16f6c9a1a2eba3da988bc3e4e3e4312d959b2994cc1e'


def queries(rows):
    for r in rows:
        instruction = v.a.texts(r['start'])[r['role']]
        for proposal in ('H','L'):
            for mode in veto.MODES:
                advice = r['hold']['aligned'] if mode=='advised' else None
                text = veto.question(instruction, proposal=='H', advice)
                header = sha(src.wire.header(text, r['images']))
                yield dict(text=text, images=r['images'], header=header)


def build(private=None):
    old, metrics, rows, original_jobs, frames = tool.verify(private)
    ledger, report = prev.result((old, metrics, rows, original_jobs, frames), read(tool.HERE/'turns.json'))
    need(pin(old)==prev.PLAN and pin(report)==ORIGIN and enc(ledger)==enc(read(tool.HERE/'ledger.json')),
         'different task or worker lineage')
    need([(x['start'],x['role'],x['state']) for x in rows] ==
         [(i,j,k) for i in (0,7,8,15) for j in range(4) for k in 'HL'], 'point order or coverage changed')
    # Use the actual outcomes identified by 443, never infer successful branches from a label.
    order = list(queries(rows))
    jobs = sorted(order, key=lambda j:j['header'])
    need(len(jobs)==128, 'wrong number of packets')
    seen = prior.a.earlier()
    for table in (read(prior.HERE/'plan.json'),old):
        for entry in table['registration']:
            v.a.register(seen, entry)
    counts = {k:len(values) for k,values in seen.items()}
    known = None if private else read(HERE/'plan.json')['registration']
    registration = []
    for n,job in enumerate(jobs):
        packet = sha(v.packet(job,frames)) if private else known[n]['packet']
        item = prior.a.manifest_item(dict(header=job['header'], packet=packet))
        v.a.register(seen, item)
        registration.append(item)
    plan = dict(origin=ORIGIN, physical=v.CLOSED, tool=prev.PLAN, compiler=v.source(Path(__file__)),
                protocol=v.source(Path(veto.__file__)), prior_distinct=counts, model=old['model'], gate=old['gate'],
                worker=old['worker'], cases=pin(rows), inputs=pin(jobs), order=pin([j['header'] for j in order]),
                registration=registration)
    return plan, metrics, rows, jobs, frames


def verify(private=None):
    data = build(private)
    need(enc(data[0])==enc(read(HERE/'plan.json')), 'changed plan or source')
    return data


if __name__=='__main__':
    need(len(sys.argv)==1, 'read only')
    doc, _, rows, jobs, _ = verify()
    print('plan',pin(doc),'points',len(rows),'queries',len(jobs),'prior',doc['prior_distinct'])
