"""Exploratory depth-band occupancy, not alignment success or a control experiment."""
import csv
from itertools import groupby
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read371 import HERE,LABELS,a,bucket,enc,lock,need,pin,read,report,save,source,task

SEAL = '828057644d2313a2e4727a140560e356ca143b00114e189534358bdbe7721f7f'


def longest(mask):
    return max((sum(1 for _ in group) for yes,group in groupby(mask) if yes),default=0)


def band(signals,role,gap,back):
    judge = task.score(signals,gap,role)
    goal = gap if role==0 else -gap
    sign = 1 if goal>0 else -1
    residual = [row[4*role]-goal for row in signals]
    inside = [abs(v)<=20000 for v in residual]
    clear = [yes and row[12]==0 and row[14]==7 for yes,row in zip(inside,signals,strict=True)]
    end = sign*residual[-1]
    need(end==sign*judge['final_target_error_um'] and (back is None or 223<=back<=255),'reference mismatch')
    return dict(sign=sign,world_um=residual[-1],signed_um=end,
                bucket=bucket(judge['strict'],judge['first_target'] is not None,end),
                at_return=sign*residual[back-1] if back else None,
                ever=any(inside),ever20=longest(inside)>=20,ever_clear20=longest(clear)>=20,
                final=inside[-1],final20=all(inside[-20:]),final_clear20=all(clear[-20:]),
                longest=longest(inside),longest_clear=longest(clear))


def describe(group):
    returns = [r for r in group if r['at_return'] is not None]
    return dict(n=len(group),measured_returns=len(returns),
                identical_last_error=sum(r['at_return']==r['signed_um'] for r in returns),
                buckets={k:sum(r['bucket']==k for r in group) for k in
                         ('no_target_contact','short','overshoot','other_gate','strict')},
                **{k:sum(r[k] for r in group) for k in ('ever','ever20','ever_clear20','final','final20','final_clear20')},
                max_ticks=max((r['longest'] for r in group),default=None),
                max_clear_ticks=max((r['longest_clear'] for r in group),default=None),
                median_world_um=median(r['world_um'] for r in group) if group else None,
                negative_world_error=sum(r['world_um']<0 for r in group))


def calculate():
    plan,by_id = lock()
    extra = read(HERE/'forced.json.gz')
    summary,tab = report(plan,by_id,extra)
    need(pin(summary)==SEAL and enc(summary)==enc(read(HERE/'summary.json')) and
         tab==(HERE/'requests.csv').read_bytes().replace(b'\r\n',b'\n'),'unsealed parent')
    by_id.update({r['key']:r for r in extra})
    groups = {k:[] for k in LABELS}
    for row,cell in zip(csv.DictReader(tab.decode('ascii').splitlines()),plan['cells'],strict=True):
        i,j = cell['index'],cell['role']
        gap = source()[i]['screens'][0]['start']['gap_um']
        need([int(row['index']),int(row['role'])]==[i,j],'request mismatch')
        for label in LABELS:
            key = cell[label] if label!='always_grant' else (cell['key'] or cell['hybrid'])
            signals = by_id[key]['motion']['signals']
            tick = row[label+'_return_tick']
            stats = band(signals,j,gap,int(tick) if tick else None)
            need(stats['signed_um']==int(row[label+'_end_error_um']) and stats['bucket']==row[label+'_bucket'] and
                 stats['at_return']==(int(row[label+'_return_error_um']) if tick else None),'direction check failed')
            if row[label+'_match']=='True':
                groups[label].append(stats)
    result = {'parent':SEAL}
    for label,values in groups.items():
        need(len(values)==summary['modes'][label]['matched'],'missing matched choice')
        result[label] = dict(all=describe(values),positive=describe([r for r in values if r['sign']==1]),
                             negative=describe([r for r in values if r['sign']==-1]))
    return result


if __name__=='__main__':
    row = calculate()
    if sys.argv[1:]==['--save']:
        save(HERE/'direction.json',row)
    else:
        need(len(sys.argv)==1 and enc(row)==enc(read(HERE/'direction.json')),'table mismatch')
    print(pin(row),enc(row).decode())
