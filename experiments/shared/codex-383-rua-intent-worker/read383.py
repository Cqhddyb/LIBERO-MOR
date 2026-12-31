"""Offline reader for the same-camera experiment: no model, simulator or raw images."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PANEL = HERE.parent/'codex-382-rua-same-view-intent'
sys.path[:0] = [str(HERE),str(PANEL)]
import read382 as panel
from read382 import cue, old, enc, read, save, pin, sha, task, PHASES, need, wire

SOURCE = '1275255c2fff3e7db448ee13523f7b3d0839023138f72074d3cafbc2ccd76ff9'
VERSION = 'same-view-qwen-v1'


def enrollment():
    p = panel.locked()
    need(pin(p)==SOURCE and old.enroll(read(old.HERE/'gate.json'))==old.GATE,'unknown endpoint or panel')
    files = (Path(__file__),HERE/'run383.py',Path(old.__file__),old.HERE/'run379.py',old.HERE/'enroll379.py')
    return dict(version=VERSION,panel=SOURCE,gate=old.GATE,cap=wire.CAP,limit_ns=old.LIMIT,
                phases={k:list(v) for k,v in PHASES.items()},
                sources={f.relative_to(ROOT).as_posix():sha(f.read_bytes().replace(b'\r\n',b'\n')) for f in files})


def lock():
    plan = enrollment()
    need(enc(plan)==enc(read(HERE/'plan.json')),'registration drift')
    return pin(plan)


def roster(phase=None):
    ids = PHASES[phase] if phase else panel.INDICES
    p = read(PANEL/'plan.json')
    need(pin(p)==SOURCE,'changed inputs')
    return [x for x in p['items'] if x['case'][1] in ids]


def key(entry):
    return pin([VERSION,old.GATE,entry['key']])


def summarize(records,entries,ids):
    need(type(records) is list and len(records)==len(entries)==len(ids)*24,'incomplete panel')
    choices,packets = {},set()
    for row,x in zip(records,entries,strict=True):
        q = tuple(x['case'])
        need(set(row)=={'key','turn'} and row['key']==key(x) and q not in choices,'wrong entry')
        t = row['turn']
        need(t['header']==x['header'] and t['packet'] not in packets,'swapped or repeated request')
        choices[q] = old.check_turn(t,cue(q),x['images'],'tool')
        packets.add(t['packet'])
    report = task.score(ids,choices)
    for a in task.ACCESS:
        turns = [row['turn'] for row,x in zip(records,entries,strict=True) if x['case'][0]==a]
        waits = sorted(t['wait_ns'] for t in turns)
        n = len(turns)
        report[a]['time_ns'] = dict(worker=sum(t['ns'] for t in turns),roundtrip=sum(waits),
                                    p50=waits[(n-1)//2],p95=waits[(95*n-1)//100])
    return dict(questions=len(choices),pairs=len(choices)//4,results=report,records=pin(records))


def verify(phase,seal):
    doc = read(HERE/(phase+'.json.gz'))
    need(set(doc)=={'phase','plan','records','summary'} and doc['phase']==phase and doc['plan']==seal and
         enc(doc['summary'])==enc(summarize(doc['records'],roster(phase),PHASES[phase])),'unverified answers')
    return doc


def permit(phase):
    seal = lock()
    tail = phase=='tail'
    need(phase in PHASES and not (HERE/(phase+'.json.gz')).exists() and
         not (HERE/'tail.json.gz').exists(),'phase already closed')
    return dict(plan=seal,phase=phase,pilot=pin(verify('pilot',seal)) if tail else None,
                keys=[key(x) for x in roster(phase)])


def full():
    seal = lock()
    rows = [r for phase in PHASES for r in verify(phase,seal)['records']]
    by = {r['key']:r for r in rows}
    entries = roster()
    need(len(by)==len(rows)==len(entries)==192,'duplicate answer')
    records = [by[key(x)] for x in entries]
    return summarize(records,entries,panel.INDICES),entries,records


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--release',choices=PHASES)
    mode.add_argument('--verify',choices=PHASES)
    mode.add_argument('--collect',action='store_true')
    args = cli.parse_args()
    if args.release:
        doc = permit(args.release)
        save(HERE/'release.json',doc)
        print('release',pin(doc),len(doc['keys']))
    elif args.verify:
        doc = verify(args.verify,lock())
        print('phase',pin(doc),doc['summary']['questions'])
    elif args.collect:
        doc = full()[0]
        print('all',pin(doc),doc)
    else:
        if args.freeze:
            save(HERE/'plan.json',enrollment())
        print('plan',lock())
