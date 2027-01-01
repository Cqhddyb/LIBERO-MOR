"""Re-score a sealed answer set against two physical alternatives, not another rollout."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit458 as audit
from audit458 import need, pin, enc, read, valid, veto

PLAN = '28e3b42c50e16c11067360d169e00dafe5afce1261b44bf4f6459b08007d14c8'


def evaluate(rows, answers):
    jobs = list(audit.queries(rows))
    expected = {j['header'] for j in jobs}
    need(len(expected)==len(jobs)==128 and type(answers) is dict and set(answers)==expected and
         all(type(x) is bool for x in answers.values()), 'expected 128 distinct Boolean answers')
    cases = []
    order = iter(jobs)
    for r in rows:
        votes = {mode:{} for mode in veto.MODES}
        for proposal in ('H','L'):
            for mode in veto.MODES:
                votes[mode][proposal] = answers[next(order)['header']]
        cases.append(dict(start=r['start'],role=r['role'],state=r['state'],strict=r['strict'],
                          advice=r['hold']['aligned'],answers=votes))
    return veto.compare(cases)


def external(data, ledger, actor, seal):
    plan, _, rows, _, _ = data
    need(pin(plan)==PLAN and pin(rows)==plan['cases'] and valid(actor) and type(ledger) is dict and
         set(ledger)=={'plan','actor','answers'} and ledger['actor']==actor and ledger['plan']==PLAN and
         pin(ledger)==seal, 'unbound submission')
    return dict(plan=PLAN, actor=actor, seal=seal, physical=plan['physical'], new_physical_trials=0,
                online=False, certified=False, **evaluate(rows,ledger['answers']))


def result(data, turns):
    plan, _, _, jobs, _ = data
    gate = read(audit.prior.HERE/'gate.json')
    need(audit.prior.a.small.qualify(gate)==plan['gate'], 'unexpected model gate')
    answers = {}
    for job, t, m in zip(jobs, turns, plan['registration'], strict=True):
        need(audit.prior.a.manifest_item(t)==m and t['header'] not in answers, 'unmatched or repeated receipt')
        answers[job['header']] = audit.src.check_turn(t,job['text'],job['images'],'feedback',gate)
    actor = audit.prev.identity(plan)
    need(actor==read(audit.tool.HERE/'ledger.json')['actor'], 'unexpected actor')
    ledger = dict(plan=PLAN, actor=actor, answers=answers)
    report = external(data, ledger, actor, pin(ledger))
    report.update(offline_calls=len(turns), turns=pin(turns), release=pin(read(HERE/'release.json')),
                  generation_ns=audit.v.a.distribution(t['ns'] for t in turns),
                  roundtrip_ns=audit.v.a.distribution(t['wait_ns'] for t in turns))
    return ledger, report


def check():
    data = audit.verify()
    release = read(HERE/'release.json')
    need(release['plan']==PLAN and release['gate']==data[0]['gate'] and release['count']==len(data[3]) and
         release['scorer']==audit.v.source(Path(__file__)) and valid(release['issuer']), 'release drift')
    ledger, report = result(data, read(HERE/'turns.json'))
    need(enc(ledger)==enc(read(HERE/'ledger.json')) and enc(report)==enc(read(HERE/'report.json')),
         'changed answers or report')
    return report


if __name__=='__main__':
    need(len(sys.argv)==1, 'read only')
    report = check()
    print('report',pin(report),'seal',report['seal'])
    print(enc(report['summary']).decode())
