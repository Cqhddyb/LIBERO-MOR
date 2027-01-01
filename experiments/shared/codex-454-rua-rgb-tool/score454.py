"""Read-only tool reliance score. No camera, inference, action issue or simulator."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit454 as a
from audit454 import ARMS, enc, need, pin, read, valid

PLAN = 'dfbeea703bc63cd69efc8871fd1de82b009a52a1553c14f1cd44f69831358347'
MODES = ('unaided',*ARMS)


def summarize(records):
    need(len(records)==64 and len({(r['start'],r['role'],r['state'],r['claim']) for r in records})==64,
         'incomplete or repeated question')
    ids = sorted({(r['start'],r['role']) for r in records})
    need(len(ids)==16 and len({i for i,j in ids})==4,'wrong requests')
    def indexed(mode,field):
        return {(r['start'],r['role'],r['state'],r['claim']):r[mode][field] for r in records}
    def arm(mode):
        correct,hold,strict = (indexed(mode,f) for f in ('correct','hold','strict_lookup'))
        def both(table,i,j,s):
            return all(table[i,j,s,c] for c in 'HL')
        def robust(table,i,j):
            return all(both(table,i,j,s) for s in 'HL')
        flips = sum(hold[i,j,s,'H']!=hold[i,j,s,'L'] for i,j in ids for s in 'HL')
        return dict(checks=len(records),high=sum(v for k,v in correct.items() if k[2]=='H'),
                    low=sum(v for k,v in correct.items() if k[2]=='L'),correct=sum(correct.values()),
                    strict_lookup=sum(strict.values()),truth_true=sum(r[mode]['answer'] for r in records),
                    both_wordings=sum(both(correct,i,j,s) for i,j in ids for s in 'HL'),
                    robust_requests=sum(robust(correct,*key) for key in ids),
                    robust_strict=sum(robust(strict,*key) for key in ids),
                    robust_starts=sum(all(robust(correct,i,j) for j in range(4)) for i in {i for i,j in ids}),
                    wording_action_flips=flips,wording_answer_flips=32-flips)
    def compare(left,right):
        paired = Counter((r[left]['correct'],r[right]['correct']) for r in records)
        return dict(both=paired[True,True],neither=paired[False,False],lost=paired[True,False],
                    gained=paired[False,True],action_flips=sum(r[left]['hold']!=r[right]['hold'] for r in records))
    def change(opposed):
        pool = [r for r in records if (r['tool']['aligned']!=r['tool']['swapped'])==opposed]
        def agree(m,r):
            return r[m]['hold']==r['tool'][m]
        return dict(n=len(pool),flips=sum(r['aligned']['hold']!=r['swapped']['hold'] for r in pool),
                    follow_both=sum(all(agree(m,r) for m in ARMS) for r in pool) if opposed else None,
                    oppose_both=sum(not any(agree(m,r) for m in ARMS) for r in pool) if opposed else None)
    return dict(starts=4,requests=16,states=32,wordings=64,arms={m:arm(m) for m in MODES},
                add_tool=compare('unaided','aligned'),swap_reading=compare('aligned','swapped'),
                opposite_advice=change(True),same_advice=change(False))


def score(rows,answers):
    jobs = a.questions(rows)
    need(type(answers) is dict and set(answers)=={j['header'] for j in jobs} and
         all(type(v) is bool for v in answers.values()),'expected a complete Boolean ledger')
    it = iter(jobs)
    records = []
    for row in rows:
        for claim in 'HL':
            r = {k:row[k] for k in ('start','role','state')}
            r.update(claim=claim,tool=row['hold'])
            values = {'unaided':row['baseline'][claim]}
            for mode in ARMS:
                values[mode] = answers[next(it)['header']]
            for mode,value in values.items():
                hold = value==(claim=='H')
                r[mode] = dict(answer=value,hold=hold,correct=hold==(row['state']=='H'),
                               strict_lookup=row['strict']['H' if hold else 'L'])
            records.append(r)
    return dict(summary=summarize(records),records=records)


def external(data,ledger,actor,seal):
    plan,_,rows,_,_ = data
    need(pin(plan)==PLAN and valid(actor) and pin(ledger)==seal and set(ledger)=={'plan','actor','answers'}
         and ledger['actor']==actor and ledger['plan']==PLAN,'not the pinned policy and submission')
    # The unaided arm belongs to 452. Never label it as the external entrant.
    result = score(rows,ledger['answers'])
    matched = actor==identity(plan)
    if not matched:
        result['summary']['add_tool'] = None
    return dict(plan=PLAN,actor=actor,seal=seal,unaided_source=a.BASE,same_actor=matched,certified=False,
                new_physical_trials=0,live=False,**result)


def identity(plan):
    return pin([plan['model'],plan['worker'],plan['gate'],'stateless-restricted-feedback'])


def result(data,turns):
    plan,_,_,jobs,_ = data
    gate = read(a.prior.HERE/'gate.json')
    need(a.prior.a.small.qualify(gate)==plan['gate'],'unverified worker')
    answers = {}
    for job,turn,reg in zip(jobs,turns,plan['registration'],strict=True):
        need(a.prior.a.manifest_item(turn)==reg and job['header'] not in answers,'repeated or wrong packet')
        answers[job['header']] = a.src.check_turn(turn,job['text'],job['images'],'feedback',gate)
    actor = identity(plan)
    need(actor==read(a.prior.HERE/'ledger.json')['actor'],'changed baseline actor')
    ledger = dict(plan=PLAN,actor=actor,answers=answers)
    report = external(data,ledger,actor,pin(ledger))
    report.update(new_offline_calls=len(turns),turns=pin(turns),release=pin(read(HERE/'release.json')),
                  generation_ns=a.v.a.distribution(r['ns'] for r in turns),
                  roundtrip_ns=a.v.a.distribution(r['wait_ns'] for r in turns))
    return ledger,report


def check():
    data = a.verify()
    permit = read(HERE/'release.json')
    need(permit['plan']==PLAN and permit['scorer']==a.v.source(Path(__file__)) and
         permit['gate']==data[0]['gate'] and permit['count']==len(data[3]) and valid(permit['issuer']),
         'release does not match the scorer')
    ledger,report = result(data,read(HERE/'turns.json'))
    need(enc(read(HERE/'ledger.json'))==enc(ledger) and enc(read(HERE/'report.json'))==enc(report),
         'altered answers or report')
    return report


if __name__=='__main__':
    need(len(sys.argv)==1,'read only')
    report = check()
    print('report',pin(report),'seal',report['seal'])
    print(enc(report['summary']).decode())
