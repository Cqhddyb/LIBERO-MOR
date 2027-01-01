"""Verify the published release and independently decode which measured continuation was used."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import score458 as score
from score458 import audit, need, read, pin

RELEASE = 'e8d3cf83618f1ab0623d82b039b957f9e156e2c23ce4fe5e60bc68acf42d0826'
TURNS = 'ed53f4472ad240d8da00aa7183b8d560440b44d9c18e4587ea455a18a8b5da9f'
LEDGER = '1f85679b614464eb772e488730dd8581709d5290a2cd2a046124183008ebd23e'
REPORT = '580fef716935ca66e36d4249184e02b9f2b98132490ca45fc69f2990cc14087e'


def recount(rows, references, claims):
    # Reconstruct risk, rescue and paired success from actual 443 outcomes, not state labels.
    checks = {m:Counter() for m in ('raw','advised')}
    correct = {m:Counter() for m in checks}
    seen = set()
    for row in rows:
        i, j, end, offer = row['start'],row['role'],row['state'],row['proposal']
        point = (i,j,end)
        need((point,offer) not in seen and offer in ('H','L'), 'incorrect pair')
        seen.add((point,offer))
        source = references[point]
        ok = {source[m]['hold']:source[m]['strict'] for m in ('live','inverse')}
        need(set(ok)=={True,False}, 'both gripper branches required')
        good = ok[offer=='H']
        alternate = ok[offer=='L']
        for mode, tally in checks.items():
            vote = claims[point,offer,mode]
            action = (offer=='H') if vote else (offer=='L')
            passes = ok[action]
            observed = row['decisions'][mode]
            need(observed['approve'] is vote and observed['hold'] is action and observed['strict_lookup'] is passes,
                 'proposal, decision or recorded outcome disagrees')
            tally.update(approved=int(vote),vetoed=int(not vote),hold=int(action),strict_lookup=int(passes),
                         at_risk=int(good and not alternate),harmed=int(good and not passes),
                         rescuable=int(not good and alternate),rescued=int(not good and passes))
            correct[mode][point] += int(passes)
    need(len(seen)==2*len(references)==64 and len(claims)==128,'incomplete receipts')
    for mode,tally in checks.items():
        pairs = Counter((i,j) for (i,j,k),n in correct[mode].items() if n==2)
        tally['both_proposals'] = sum(pairs.values())
        tally['all_four'] = sum(v==2 for v in pairs.values())
        tally['full_starts'] = sum(all(pairs[i,j]==2 for j in range(4)) for i in {key[0] for key in references})
    return checks


def verify():
    report = score.check()
    ledger, turns = read(HERE/'ledger.json'), read(HERE/'turns.json')
    history = read(audit.v.LIVE/'report.json')
    need(pin(history)==audit.v.CLOSED and pin(report)==REPORT and pin(ledger)==LEDGER and pin(turns)==TURNS and
         report['release']==RELEASE,'not the independently pinned example')
    refs = {(r['start'],r['role'],'H' if r['end']==150 else 'L'):r for r in history['rows']}
    _,_,_,jobs,_ = audit.verify()
    # Decode proposal and tool condition from actual visible question content rather than its ordinal.
    by_image = {tuple(r['images']):k for k,r in refs.items()}
    need(len(by_image)==len(refs)==32, 'ambiguous hand-back')
    claims = {}
    for job, turn in zip(jobs,turns,strict=True):
        point = by_image[tuple(job['images'])]
        lines = job['text'].splitlines()
        offer, = [s for s in lines if s.startswith('Skill proposal: ')]
        proposal = {'Skill proposal: HOLD.':'H','Skill proposal: OPEN.':'L'}[offer]
        mode = 'advised' if any(s.startswith('Front camera tool recommendation') for s in lines) else 'raw'
        key = point,proposal,mode
        need(key not in claims and job['header']==turn['header'] and
             turn['value'] is ledger['answers'][job['header']], 'ambiguous or missing vote')
        claims[key] = turn['value']
    counts = recount(report['rows'], refs, claims)
    for mode, values in counts.items():
        need(all(report['summary']['modes'][mode][k]==v for k,v in values.items()),'independent count mismatch')
    return counts


if __name__=='__main__':
    need(len(sys.argv)==1,'read only')
    print(audit.enc(verify()).decode())
