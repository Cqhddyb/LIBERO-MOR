"""What would a different final command representation do *after* the last reply?

Only for the sealed 16-position tabletop pilot and its fixed skills. Rejoin actual
choices to measured alternatives. Never generate answers, time or missing actions.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE/'scripts'),str(BASE/'experiments/shared/codex-325-rua-block-fidelity')]
import vla_diag_rua_tabletop_participant as pilot
import vla_diag_rua_tabletop_controls as op
import verify325 as checked
from verify325 import original as physics, need, pin

VERSION = 'rua-final-command-v1'
MODES = ('f32','q127','q7')
METRICS = op.METRICS


def terminal_variant(mode,code,source,lookup,executions):
    """Refuse substitutions before a question, even if a scalar outcome happens to match."""
    need(mode in MODES[1:] and code=='01' and len(source)==32, 'not a last-command intervention')
    out = []
    for i,base in enumerate(source):
        choice = lookup[mode,code,i]
        kind,j = choice['ref']
        need(kind in ('source','fresh') and type(j) is int and j>=0, 'unknown path reference')
        changed = source[j] if kind=='source' else executions[j]['result']
        data,old = changed['physical'],base['physical']
        need(changed['ticket']==base['ticket'] and changed['replay']==pin(data) and
             data['commands']==choice['commands'] and data['modes']==old['modes'], 'wrong replay or branch')
        physics.same_before(old,data,2)
        out.append(changed)
    return out


def controls():
    """Reconstruct all branches under both goals. Do not select on a model's choices."""
    root = checked.HERE
    plan,executions,host = (checked.read(root/name) for name in ('plan.json.gz','receipts.json.gz','card.json'))
    checked.verify(plan,executions,host)
    rebuilt,lookup = physics.schedule(plan['assignments'])
    need(pin(rebuilt)==checked.PLAN and physics.SOURCE==pilot.panel.SEALED, 'control identity changed')
    source = physics.originals()
    banks = {'f32':source}
    for mode in MODES[1:]:
        banks[mode] = terminal_variant(mode,'01',source,lookup,executions)
    grids = {}
    for mode,bank in banks.items():
        tab = grids[mode] = physics.card.grid(bank)
        physics.parent.independent(bank,tab)
        need(op.summarize(tab)['intent_positions']==16,'pilot grid incomplete')
    return source,grids


def positions(grid):
    need(op.summarize(grid)['intent_positions']==16 and {k[0] for k in grid}==set(range(4)), 'incomplete roster')
    return sorted(grid)


def required(grid,metric):
    """Opportunities are a property of *this* interface, not its chosen trajectories."""
    need(metric in METRICS, 'unknown endpoint')
    groups = sorted({k[:2] for k in positions(grid)})
    out = set()
    for slot,goal in groups:
        paths = [op.paths(start,goal,grid[slot,goal,start]) for start in op.GOALS]
        if op.category(paths,metric)=='must_switch':
            out.add((slot,goal))
    return out


def choices(doc,source,grid):
    """Caller verifies the ledger and independent seal first. Never correct a wrong destination."""
    actual = {}
    for (question,_,_),row in zip(pilot.inputs(),doc['records'],strict=True):
        pos = question['slot'],question['goal'],question['initial']
        q = row['receipt']
        offset = 4*(question['index']//2)
        tab = pilot.fresh.control(question,row,source[offset:offset+4])
        need(pos not in actual and tab==grid[pos] and row['index']==question['index'], 'unmatched original run')
        arm,n = q['arm'],len(q['returns'])
        need(1<=n<=3 and (arm is not None)==(n==3) and len(q['decisions'])==min(n,2) and
             [d['tick'] for d in q['decisions']]==[280,560][:min(n,2)], 'unrecorded continuation')
        if arm is not None:
            need(arm in op.ARMS and tab[arm]==q['outcome'], 'physical selection mismatch')
        actual[pos] = dict(index=row['index'],arm=arm,grants=n)
    need(sorted(actual)==positions(grid), 'unpaired positions')
    return actual


def transition(flags):
    counts = Counter()
    for a,b in flags:
        need(type(a) is type(b) is bool, 'nonbinary comparison')
        counts[a,b] += 1
    n = sum(counts.values())
    both,loss,gain,neither = (counts[k] for k in ((True,True),(True,False),(False,True),(False,False)))
    return dict(n=n,before=both+loss,after=both+gain,both=both,loss=loss,gain=gain,neither=neither,
                net=gain-loss,delta=(gain-loss)/n if n else None)


def evaluate(grid,actual):
    need(positions(grid)==sorted(actual),'wrong participant roster')
    rows = {}
    for pos in positions(grid):
        values = grid[pos]
        choice = actual[pos]
        arm = choice['arm']
        need(arm in (*op.ARMS,None) and type(choice['grants']) is int and 1<=choice['grants']<=3 and
             (arm is not None)==(choice['grants']==3),'unknown or unexecuted branch')
        state = values['keep']['start']
        # Independent of terminal success, choose the prescribed retry and final route.
        actions = ('keep','regrasp_a') if pos[1]==pos[2] else ('reroute_b','both')
        correct = state in op.STARTS[:2] and arm==actions[int(state=='wrong_bin')]
        rows[pos] = dict(correct=correct,**{m:arm is not None and values[arm][m] for m in METRICS})
    return rows


def switch_passes(rows,keys,metric):
    result = set()
    for slot,goal in keys:
        pair = [rows[slot,goal,start] for start in op.GOALS]
        if all(r['correct'] and r[metric] for r in pair):
            result.add((slot,goal))
    return result


def switch_stats(old,new,prior,current):
    need(prior<=old and current<=new, 'success outside opportunity set')
    common = old & new
    return dict(original=len(old),changed=len(new),removed=len(old-new),added=len(new-old),
                original_pass=len(prior),changed_pass=len(current),
                original_rate=len(prior)/len(old) if old else None,
                changed_rate=len(current)/len(new) if new else None,
                on_common=transition((k in prior,k in current) for k in common),
                passed_removed=len(prior-new),passed_added=len(current-old))


def summarize(grids,actual):
    need(set(grids)==set(MODES),'all three precision levels required')
    order = sorted(actual,key=lambda p:actual[p]['index'])
    need([actual[k]['index'] for k in order]==list(range(16)), 'duplicate or missing request')
    results = {mode:evaluate(grids[mode],actual) for mode in MODES}
    baseline = results['f32']
    metrics = {}
    for m in METRICS:
        opportunities = {mode:required(grids[mode],m) for mode in MODES}
        wins = {mode:switch_passes(results[mode],opportunities[mode],m) for mode in MODES}
        details = {}
        for mode in MODES:
            def matched(keys):
                return transition((baseline[k][m],results[mode][k][m]) for k in keys)
            details[mode] = dict(positions=matched(order),by_reset=[matched(k for k in order if k[0]==s)
                                      for s in range(4)],
                switches=switch_stats(opportunities['f32'],opportunities[mode],wins['f32'],wins[mode]),
                required=[list(k) for k in sorted(opportunities[mode])],
                passed=[list(k) for k in sorted(wins[mode])])
        metrics[m] = details
    issued = [k for k in order if actual[k]['arm'] is not None]
    rows = [dict(**actual[k],position=list(k),outcomes={mode:results[mode][k] for mode in MODES}) for k in order]
    return dict(schema=VERSION,reference=physics.SOURCE,transport=checked.LEDGER,positions=len(rows),resets=4,
                final_grants=len(issued),no_final_grant=len(rows)-len(issued),
                selected_paths=len({(k[0],k[2],actual[k]['arm']) for k in issued}),
                metrics=metrics,rows=rows,model_calls=0,new_rollouts=0,online_score=None)


def score(document,plan,seal,worker=None,worker_seal=None):
    need((worker is None)==(worker_seal is None) and (worker is None or pin(worker)==worker_seal),
         'wrong worker seal')
    original = pilot.score(document,plan,seal,worker)
    source,grids = controls()
    result = summarize(grids,choices(document,source,grids['f32']))
    for m in METRICS:
        base = result['metrics'][m]['f32']
        old = original['switches']['fixed_goal'][m]
        need(base['positions']['before']==original['score']['total'][m] and
             base['switches']['original']==old['physical']['must_switch'] and
             base['switches']['original_pass']==old['both_correct_and_completed'], 'original score mismatch')
    return dict(result,plan=plan,seal=seal,worker=worker_seal)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--ledger',type=Path,required=True)
    cli.add_argument('--plan',required=True)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--worker',type=Path)
    cli.add_argument('--worker-seal')
    cli.add_argument('--text',action='store_true')
    args = cli.parse_args()
    doc = score(pilot.archive(args.ledger),args.plan,args.seal,
                pilot.archive(args.worker) if args.worker else None,args.worker_seal)
    if args.text:
        print('Final grants / positions:',doc['final_grants'],'/',doc['positions'])
        for key,levels in doc['metrics'].items():
            for mode,item in levels.items():
                a,b = item['positions'],item['switches']
                print(key,mode,'completed',a['after'],'gained',a['gain'],'lost',a['loss'],
                      'switch passes / required',b['changed_pass'],'/',b['changed'])
        print('Recorded choices on measured paths. Not live reruns or extra trials.')
    else:
        print(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False))
