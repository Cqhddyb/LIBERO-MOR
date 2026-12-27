"""Recount 131 costs. Do not equate two measured intervals with a live declaration deadline."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-131-rua-living-hybrid')]
from vla_diag_rua_declaration import measured_floor
import card131 as original
from card131 import encode,live,need,sha,skill

REF = 14_000_000_000


def detail(row):
    o = row['online']
    full = o['clock']['full']
    waits = [q['wait_ns'] for q in o['decisions']]
    need(len(waits)==4 and all(q['reused'] is False for q in o['decisions']) and full['ticks']==280 and
         abs(full['sim_s']-14)<1e-7 and full['complete_calls']==3 and full['inflight_calls']==0 and
         all(round(full[k]*1e9)==sum(waits[:3]) for k in ('blocked_s','request_sum_s','request_union_s')),
         'unknown, reused or overlapping calls')
    floor = measured_floor(control_ns=round(full['wall_s']*1e9),post_ns=o['post_ns'],waits_ns=waits,reference_ns=REF)
    strict = row['physical']['process']['terminal']['strict']
    return dict(key=row['key'],fault=row['fault'],strict=strict,declared=live.words(row)[3],**floor)


def group(rows):
    late = [row for row in rows if row['measured_at_least']]
    totals = {k:sum(r[k] for r in rows) for k in ('control_ns','post_ns','measured_ns','wait_ns','control_wait_ns',
              'final_wait_ns','other_measured_ns','control_below','measured_at_least','crossing','wait_at_least','strict')}
    need(totals['control_below']-totals['crossing']==len(rows)-len(late),'clock partition')
    def labels(items):
        return dict(n=len(items),strict=sum(r['strict'] for r in items),done=sum(r['declared']=='DONE' for r in items),
                    verified_done=sum(r['strict'] and r['declared']=='DONE' for r in items))
    return dict(n=len(rows),**totals,all_outcomes=labels(rows),at_least_reference=labels(late),
                crossed_by_final_segment=labels([r for r in rows if r['crossing']]))


def recount():
    source,records = original.checked_data()
    rows = [detail(item['row']) for item in records]
    need(len({r['key'] for r in rows})==len(rows)==40 and len(rows)*4==source['agent_calls'],'lost rows')
    result = dict(protocol='atlas-rua-terminal-clock-149-v1',parent=source['ledger'],per_episode_reference_ns=REF,
                  new_calls=0,new_trials=0,elapsed_is_lower_bound=True,live_deadline_identified=False,rows=rows)
    for name,subset in [('dev',rows[:8]),('transfer',rows[8:])]:
        x = group(subset)
        cost = source[name]['cost']
        for field,old_key in [('control_ns','control_wall_s'),('post_ns','post_action_s'),
                              ('control_wait_ns','control_blocked_s'),('final_wait_ns','declaration_blocked_s')]:
            need(abs(x[field]/1e9-cost[old_key])<.00000051,'timing does not reconcile with original ledger')
        result[name] = dict(all=x,normal=group(subset[::2]),interrupted=group(subset[1::2]))
        need(all(r['fault']==bool(i%2) for i,r in enumerate(subset)),'misaligned arm')
    return result


def check(publish=False):
    value = recount()
    path = HERE/'clock.json'
    if publish:
        skill.save(path,value)
    need(encode(value)+b'\n'==skill.raw(path),'published clocks changed')
    return value


def display(value):
    for name in ('dev','transfer'):
        x = value[name]['all']
        print('149 |',name,'| segments total >= 14 s:',x['measured_at_least'],'/',x['n'],
              '| crossing after adding final segment:',x['crossing'],'| lower bound only, not a live timeout')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--publish',action='store_true')
    data = check(ap.parse_args().publish)
    display(data)
    print(sha(encode(data)))
