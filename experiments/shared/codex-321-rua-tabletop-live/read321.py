"""Tabletop host qualification. Only the offline compare() opens the outcome reference."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CONTROL = HERE.parent/'codex-319-rua-tabletop-controls'
sys.path[:0] = [str(CONTROL),str(HERE.parent/'codex-305-rua-live-camera'),str(HERE.parent/'codex-300-rua-live-split')]
import read319 as reference
from read319 import read,pin,need,PILOT,score
import plan300 as old
from plan300 import h,api
import vla_diag_rua_composed_live as bridge
from capture305 import verify_camera

SEALED = '9075439d3e31522cf46ae7d99f0bde9a5c9b5b372d91836e1d18890f6fe50d04'
VERSION = 'tabletop-live-composed-fixture-v1'


@lru_cache(None)
def panel():
    tickets = reference.roster('pilot',PILOT)
    views = read(reference.PARENT/'pilot.json.gz')
    need(pin(views)==PILOT and len(views)==8,'changed first hand-backs')
    questions = []
    for t,v in zip(tickets[::4],views,strict=True):
        frame = v['views'][-1]
        objects = [obj.removeprefix('akita_').replace('_',' ') for obj in t['scene'].split('--')[2:]]
        for goal in score.GOALS:
            user = h.instruction(objects,goal)
            messages = [api.prompt(user,f) for f in api.FIELDS]
            q = dict(index=len(questions),slot=t['slot'],initial=t['branch'],goal=goal,objects=objects,
                     reset=t['reset'],prefix=t['source']['prefix'],handback=t['handback'],rgb=frame['rgb'],
                     prompts=[h.sha(s.encode()) for s in messages],question=h.question(messages[0],frame['rgb']))
            need(t['capture']==frame['capture'] and t['handback']==frame['before'] and frame['tick']==280,
                 'unbound first observation')
            questions.append(q)
    need(len(questions)==len({q['question'] for q in questions})==16,'repeated first question')
    return questions


def config():
    return bridge.manifest('composed','direct',pin([VERSION,'synthetic']),pin([old.synthetic(i) for i in range(16)]))


def plan():
    return dict(schema=VERSION,initial=pin(panel()),profile=old.CONTROL,config=pin(config()),source=PILOT,
                horizon=840,workers=4,ids=list(range(16)),synthetic=True)


def answers(i):
    # For direct coding: location=false, so the intent bit alone sets the retry decision.
    return ['false',*old.synthetic(i)]


def verify(q,row):
    need(set(row)=={'index','registration','receipt','reset_ns','elapsed_ns','physical','camera','events','replay'},
         'unexpected trial fields')
    old.verify(q,old.CONTROL,row)
    verify_camera(row)
    events = row['events']
    stats = bridge.verify([row],events,config())
    need(stats['outer_questions']==2 and stats['peer_calls']==3 and
         [c['answer'] for e in events for c in e['calls']]==answers(q['index']),'unexpected fixture output')
    return stats


def verify_all(rows):
    stats = [verify(q,r) for q,r in zip(panel(),rows,strict=True)]
    grants = bridge.packet.handbacks(rows)
    arms = Counter(r['receipt']['arm'] for r in rows)
    need(grants['issued']==grants['returned_on_tick']==48 and arms==dict.fromkeys(score.ARMS,4),
         'missing grant or unexercised route')
    return dict(schema=VERSION,plan=pin(plan()),ledger=pin(rows),positions=len(rows),arms=dict(arms),grants=grants,
                verified_ticks=sum(r['replay']['ticks'] for r in rows),
                independent_replay_pairs=sum(len(r['replay']['images']) for r in rows),
                fresh_pair_renders=sum(len(r['camera']['productions']) for r in rows),
                inner=sum(s['peer_calls'] for s in stats),outer=sum(s['outer_questions'] for s in stats),
                model_calls=0,model_latency=None,score=None)


def compare(rows):
    """Only after receiving the sealed live records. No path from this function to the actor."""
    summary = verify_all(rows)
    controls = read(CONTROL/'pilot.json.gz')
    need(pin(controls)==SEALED,'unknown reference')
    reference.report('pilot',PILOT,controls)
    truth = reference.card.grid(controls)
    lookup = {(t['slot'],t['branch'],t['arm']):r for r in controls for t in [r['ticket']]}
    wrong = 0
    for q,r in zip(panel(),rows,strict=True):
        d = r['receipt']
        expected = lookup[q['slot'],q['initial'],d['arm']]
        out = truth[q['slot'],q['goal'],q['initial']][d['arm']]
        need(expected['replay']==r['physical'] and pin(out)==pin(d['outcome']) and
             expected['physical']['ends']==[g['end']['state'] for g in d['returns']],
             'live behavior diverged from the matched physical control')
        wrong += (d['decisions'][1]['value']=='true')!=(q['goal'][-1]=='r')
    need(wrong==8,'second answer silently corrected')
    return dict(summary,reference=SEALED,matched=len(rows),wrong_second_route_preserved=wrong)


if __name__=='__main__':
    need(sys.argv[1:] in (['plan'],['verify']),'use plan or verify')
    if sys.argv[1]=='plan':
        print(pin(panel()),pin(plan()))
    else:
        result = compare(read(HERE/'fixture.json.gz'))
        need(pin(result)==pin(read(HERE/'card.json')),'changed summary')
        print(pin(result),result)
