"""Bind recorded selections to independently executed continuations. Standard library only."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PROBE = HERE.parent/'codex-306-rua-return-probes'
sys.path[:0] = [str(PROBE),str(HERE.parents[2]/'scripts')]
import exam306 as p
import independent306 as independent
from exam306 import need,pin
import vla_diag_rua_paired_utility as api

PINS = {'dev':'c11f5a8cce014c8bf8c3f7eecbb68cb963b67cf92c6433a751828d7fea3af599',
        'transfer':'6312077eb5694a1936c15cd8dfaf6c863adb09b73543046d10994333219f553e'}


def joined(scope):
    inputs = p.host.read(PROBE/(scope+'.json.gz'))
    need(pin(p.score(scope,inputs))==PINS[scope]==independent.recount(scope),'response record changed')
    plan, order = p.build(scope)
    answers = p.host.audit(inputs,plan,p.ANCHOR)
    old = p.audit300.old
    label, digest = ('pilot',old.PILOT) if scope=='dev' else ('rest',p.audit300.REST)
    raw = old.checked(label,digest)
    grid = api.judge.grid(raw)
    from recount293 import independent as verify
    verify(raw,grid)
    roster = p.prev.public()[:16] if scope=='dev' else p.prev.public()[16:]
    choices = {}
    for j,field,keys in order:
        if field!='retry':
            continue
        q = roster[j]
        k = q['slot'],q['goal'],q['initial']
        t = raw[4*(j//2)]['ticket']
        need(k not in choices and k in grid and q['initial']==t['branch'] and q['slot']==t['slot'] and
             q['reset']==t['reset'] and q['handback']==t['handback'] and q['prefix']==t['source']['prefix'],
             'wrong hand-back')
        choices[k] = {code:answers[key] for code,key in keys.items()}
    need(len(choices)==len(roster)==len(grid),'dropped positions')
    return grid, choices, digest, pin(inputs)


def report(scope):
    grid, choices, controls, log = joined(scope)
    results = api.summarize(choices,grid)
    # Separate, direct-path accounting and enumeration of every intact donor/recipient pair.
    for code in api.probe.CODES:
        for metric in api.METRICS:
            check_direct(grid,choices,metric,code,results[code][metric])
    return dict(scope=scope,inputs=dict(questions=PINS[scope],receipt=log,controls=controls),
                positions=len(grid),new_actions=0,new_model_calls=0,results=results)


def check_direct(grid, choices, metric, code, result):
    # Independently route by the requested destination of B with the original 296 tool decoder.
    frames = sorted({k[0] for k in grid})
    n = len(frames)
    pair, hit, baseline = 0,0,0
    sums = dict.fromkeys(result['reassigned']['numerators'],0)
    for g,b in api.AXES:
        for retry in (False,True):
            arm,operations = p.prev.h.route(b,(retry,g[-1]))
            need(operations[1]==('second',g[-1]) and
                 arm==(('keep','reroute_b'),('regrasp_a','both'))[int(retry)][int(b!=g)],'route drift')
    for s in frames:
        table = {}
        for g,b in api.AXES:
            table[g,b] = [grid[s,g,b][p.prev.h.route(b,(retry,g[-1]))[0]][metric] for retry in (False,True)]
            baseline += table[g,b][0]
        for donor in frames:
            for g in api.GOALS:
                k = 0
                for b in api.GOALS:
                    reply = choices[donor,g,b][code]
                    ask = reply==('false' if code=='reverse' else 'true')
                    held,changed = table[g,b]
                    fail = reply=='INVALID'
                    success = not fail and (changed if ask else held)
                    k += success
                    sums['matched'] += success
                    sums['retry'] += ask
                    sums['invalid'] += fail
                    sums['gain'] += success and not held
                    sums['lost_to_retry'] += held and ask and not changed
                    sums['lost_to_tie'] += held and fail
                sums['both_placements'] += k==2
                if s==donor:
                    hit += k
                    pair += k==2
    a = result['observed']
    need((baseline,hit,pair)==(a['hold_baseline'],a['matched'],a['both_placements']) and
         sums==result['reassigned']['numerators'] and n==result['reassigned']['denominator'], 'assignment recount')


if __name__=='__main__':
    need(sys.argv[1:] in (['verify'],['freeze']),'freeze or verify')
    results = {k:report(k) for k in PINS}
    target = HERE/'utility.json'
    if sys.argv[1]=='freeze':
        with target.open('x',encoding='utf8',newline='\n') as out:
            out.write(json.dumps(results,sort_keys=True,indent=2)+'\n')
    need(pin(results)==pin(json.loads(target.read_bytes())),'utility summary changed')
    print(pin(results))
    for phase,r in results.items():
        for code,d in r['results'].items():
            y = d['witnessed']
            print(phase,code,y['observed'],y['reassigned'])
