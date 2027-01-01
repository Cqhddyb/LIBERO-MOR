"""Read an aligned visual-release answer ledger and a separate, input-bound timer ledger. No rollout."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT/'experiments'/'shared'
CROSS = SHARED/'codex-444-rua-view-polarity'
sys.path.insert(0,str(CROSS))
import cross
from cross import need, pin, read

PANEL = 'c312dd4a739f6c5ce404ea8f758ce6dda460b7e80c92c85f8cae2579488addd2'
TICK_NS = 50_000_000
DURATION = 280
WINDOW = 40
VERSION = 'visual-release-availability-1'
ORIGINAL_STARTS = (0,7,8,15)
WORDINGS = ('original','reversed')


def durations(source):
    need(type(source) is dict and set(source)=={'generation_ns','roundtrip_ns'}, 'wrong clock')
    inner,outer = source['generation_ns'],source['roundtrip_ns']
    need(type(inner) is type(outer) is int and 0<inner<=outer<2**63, 'invalid nested timers')
    return inner,outer


def clock(source, handoff):
    need(type(handoff) is int and handoff in (150,210), 'wrong handoff')
    gen,delivery = ((x+TICK_NS-1)//TICK_NS for x in durations(source))
    task = DURATION-handoff
    return dict(first_miss='generation' if gen>=WINDOW else 'exchange' if delivery>=WINDOW else 'fits',
                status='active' if delivery<WINDOW else 'slot_expired' if delivery<task else 'task_expired',
                authority_ticks_left=max(0,WINDOW-delivery),task_ticks_left=max(0,task-delivery))


def rate(k,n):
    need(0<=k<=n,'count outside denominator')
    return dict(count=k,denominator=n,rate=k/n if n else None)


def summarize(rows):
    available = sum(r['status']=='active' for r in rows)
    correct = sum(r['correct'] for r in rows)
    joint = sum(r['correct'] and r['status']=='active' for r in rows)
    status = Counter(r['status'] for r in rows)
    miss = Counter(r['first_miss'] for r in rows)
    need(len(rows)>0 and available==miss['fits'] and
         all((r['status']=='active')==(r['first_miss']=='fits')==(r['authority_ticks_left']>0) for r in rows),
         'inconsistent opportunity')
    return dict(questions=len(rows),correct=correct,available=available,
                late_but_correct=correct-joint,available_but_wrong=available-joint,
                correct_and_available=joint,correct_when_available=rate(joint,available),
                first_miss={k:miss[k] for k in ('generation','exchange','fits')},
                status={k:status[k] for k in ('active','slot_expired','task_expired')})


def aligned(panel,answer_card):
    """Return only physically coherent photographs; do not assign a state to mixed camera times."""
    need(pin(panel)==answer_card['panel']==PANEL, 'not the visual-release crossing')
    for item,answer in zip(panel['rows'],answer_card['rows'],strict=True):
        i,j = item['start'],item['role']
        need((i,j)==(answer['start'],answer['role']), 'unpaired request')
        original = 'H' if (ORIGINAL_STARTS.index(i)+j)%2==0 else 'L'
        for state,h in [('H',150),('L',210)]:
            for prompt in 'HL':
                code = state*2+prompt
                owner = 'original' if original==prompt else 'reversed'
                yield item['keys'][code],dict(start=i, role=j, handoff=h, wording=owner,
                    hold=answer['semantic_hold'][code],correct=answer['coherent_correct'][code],
                    lockstep_strict=answer['strict_lookup'][code])


def score(actor,ledger,seal,timers,timer_pin):
    panel = read(CROSS/'panel.json')
    answers = cross.external(panel,PANEL,actor,ledger,seal)['card']
    need(type(timers) is dict and pin(timers)==timer_pin and set(timers)=={'panel','actor','ledger','timings'}
         and timers['actor']==actor and timers['panel']==PANEL and timers['ledger']==seal,
         'different actor, inputs, ledger or timer seal')
    times = timers['timings']
    need(type(times) is dict and set(times)==cross.validate(panel) and len(times)==128, 'incomplete timer set')
    for record in times.values():
        # Schema validation only, including the 64 conflict rows. Those rows have no physical clock.
        durations(record)
    rows = [dict(**a,**clock(times[key],a['handoff'])) for key,a in aligned(panel,answers)]
    need(len(rows)==len({(x['start'],x['role'],x['handoff'],x['wording']) for x in rows})==64,
         'incomplete crossing')
    groups = {str(h):{w:summarize([r for r in rows if (r['handoff'],r['wording'])==(h,w)]) for w in WORDINGS}
              for h in (150,210)}
    return dict(version=VERSION, actor=actor,panel=PANEL,ledger=seal,timers=timer_pin,
                response_deadline_ns=(WINDOW-1)*TICK_NS,starts=4,requests=16,states=32,coherent=64,
                excluded_conflicts=64,overall=summarize(rows),groups=groups,certified=False,
                new_predictions=0,new_executions=0,online_pace=None,rows=rows)


def external_args(parser):
    parser.add_argument('--actor',required=True,help='independently pinned policy SHA-256')
    parser.add_argument('--ledger',required=True,type=Path,help='complete 444 answer ledger')
    parser.add_argument('--seal',required=True,help='pinned canonical digest of that ledger')
    parser.add_argument('--timers',required=True,type=Path,help='complete keyed timing ledger')
    parser.add_argument('--timer-pin',required=True,help='pinned canonical digest of the timing ledger')


def submitted(args):
    return score(args.actor,read(args.ledger),args.seal,read(args.timers),args.timer_pin)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    external_args(cli)
    print(json.dumps(submitted(cli.parse_args()),sort_keys=True,allow_nan=False))
