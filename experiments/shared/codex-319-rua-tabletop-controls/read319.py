"""Bind 267 trajectories, 317 screening, 318 captures and one matched four-arm block per prefix."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent/'codex-318-rua-tabletop-frames'
ORIGINAL = HERE.parent/'codex-293-rua-split-repair'
sys.path[:0] = [str(PARENT),str(ORIGINAL)]
import read318 as frames
from read318 import read,pin,need
import vla_diag_rua_split_card as card
import vla_diag_rua_split_repair as score
import vla_diag_rua_tabletop_controls as opportunities
import vla_diag_rua_tabletop_handback as window
from recount293 import independent

PILOT = '66266eb025aa3f57d0e0e4968d7d05ece5a0e2d50402a747560c8658b728bf1f'
PROTOCOL = 'atlas-tabletop-matched-controls-v1'


@lru_cache(None)
def roster(phase,views):
    need((phase=='pilot' and views==PILOT) or (phase=='rest' and score.valid(views) and views!=PILOT),
         'unknown view parent')
    captures = read(PARENT/(phase+'.json.gz'))
    selected = frames.inputs()[0]
    selected = selected[:8] if phase=='pilot' else selected[8:]
    need(frames.api.report(selected,captures)['receipts']==views,'different camera records')
    plan = read(frames.SOURCE/'plan.json.gz')
    need(pin(plan)==frames.api.PLAN,'different controls')
    jobs = []
    for t,r in zip(selected,captures,strict=True):
        j = plan['jobs'][t['source']]
        source = dict(index=t['source'],key=t['key'],token=t['token'],prefix=r['prefix'],commands=t['commands'],
                      receipt=t['replay'],sample=pin(r),protocol=PROTOCOL)
        jobs.extend(score.orders(dict(source=source),r['views'][-1],j['slot'],j['scene'],j['reset'],j['goal']))
    need(len(jobs)==len({t['key'] for t in jobs})==(32 if phase=='pilot' else 1280) and
         all((t['slot']<4)==(phase=='pilot') for t in jobs),'unmatched branch roster')
    return jobs


def grant(phase,views,parent=None):
    need((phase=='pilot' and parent is None) or (phase=='rest' and score.valid(parent)),'wrong pilot seal')
    jobs = roster(phase,views)
    return dict(protocol=PROTOCOL,phase=phase,parent=parent,views=views,plan=pin(jobs),
                workers=8 if phase=='pilot' else 16,count=len(jobs))


def report(phase,views,rows):
    jobs = roster(phase,views)
    originals = frames.inputs()[1]
    for t,r in zip(jobs,rows,strict=True):
        d = originals[t['source']['index']]['physical']
        score.verify(t,r,card.names(t['scene']),d)
    tab = card.grid(rows)
    independent(rows,tab)
    for t in jobs[::4]:
        d = originals[t['source']['index']]['physical']
        loc = window.window(d['streams'],280)['location']
        for g in score.GOALS:
            need(tab[t['slot'],g,t['branch']]['keep']['start']==window.relative(loc,g),'hand-back label drift')
    overview = card.report(rows,tab)
    return dict(protocol=PROTOCOL,phase=phase,views=views,plan=pin(jobs),evidence=overview,
                opportunities=opportunities.summarize(tab))


if __name__=='__main__':
    need(sys.argv[1:] in (['plan'],['pilot'],['rest']),'expected plan, pilot or rest')
    mode = sys.argv[1]
    if mode=='plan':
        q = grant('pilot',PILOT)
        print(q['plan'],pin(q))
    else:
        views = pin(read(PARENT/(mode+'.json.gz')))
        rows = read(HERE/(mode+'.json.gz'))
        doc = report(mode,views,rows)
        need(pin(doc)==pin(read(HERE/(mode+'-card.json'))),'card mismatch')
        print(pin(rows),pin(doc),doc['opportunities'])
