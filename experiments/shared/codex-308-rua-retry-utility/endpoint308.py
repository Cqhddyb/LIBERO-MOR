"""Post hoc: do missing action witnesses mean that the final task failed?"""
from collections import Counter
from pathlib import Path
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read308 import HERE,joined,need,pin


def compare(scope):
    result = json.loads((HERE/'utility.json').read_bytes())
    need(pin(result)=='cd4d9e77f335042c7f03708075132b98e054e224a72b87913d942ac2faa636a9','changed reference')
    grid,choices,_,_ = joined(scope)
    ref = result[scope]['results']['reverse']
    stats = Counter()
    groups = {}
    lost = Counter()
    for key,panel in grid.items():
        _,g,b = key
        answer = choices[key]['reverse']
        same = g==b
        hold = panel['keep' if same else 'reroute_b']
        if answer=='INVALID':
            stats['no_path'] += 1
            continue
        retry = answer=='false'
        out = panel['regrasp_a' if same else 'both'] if retry else hold
        need(not out['witnessed'] or out['strict'],'witness without strict completion')
        need(out['strict_not_witnessed']==(out['strict'] and not out['witnessed']),'inconsistent verdict')
        stats['both' if out['witnessed'] else 'strict_only' if out['strict'] else 'neither'] += 1
        for metric in ('strict','witnessed'):
            if hold[metric] and not out[metric]:
                lost[metric] += 1
        if hold['witnessed'] and not out['witnessed']:
            lost['also_strict_failure' if not out['strict'] else 'still_strict'] += 1
        if out['strict_not_witnessed']:
            z = groups.setdefault(out['start'],Counter())
            z.update(n=1,retry=int(retry),held_strict=int(hold['strict']),held_witness=int(hold['witnessed']))
            for k in ('first_transport','second_grip_a','second_lift_a','second_carry_a','carry_b',
                      'transport','supported','opposite','supported_exclusive','unavailable','low_impact'):
                z[k] += int(out[k])
    n = ref['witnessed']['observed']
    need(sum(stats.values())==n['positions'] and stats['no_path']==n['invalid'] and stats['both']==n['matched']
         and stats['strict_only']==ref['strict']['observed']['matched']-n['matched'] and
         lost['also_strict_failure']+lost['still_strict']==lost['witnessed'] and
         all(lost[k]==ref[k]['observed']['lost_to_retry'] for k in ('strict','witnessed')),'recount mismatch')
    return dict(reverse=dict(status=dict(stats),loss=dict(lost),strict_only_by_start=groups))


if __name__=='__main__':
    for scope in ('dev','transfer'):
        print(scope,json.dumps(compare(scope),sort_keys=True))
