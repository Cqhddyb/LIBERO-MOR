"""Check the released comparisons, not the private captures."""
from pathlib import Path
import math
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import vla_diag_reset_witness as w
import pilot507 as setup
from pilot507 import check

FLAGS = ('state_exact','qpos_exact','qvel_exact','time_exact','contacts_equal','eef_exact','target_exact','goal_equal')


def audit(d):
    check(set(d)=={'schema','protocol','bundle','stack','modes','receipts','shape','repeatable','pairs','models'}
          and d['schema']=='core-settling-pilot-v1' and d['models']==0 and d['stack']==setup.ENV
          and d['protocol']==w.pin(w.PROTOCOL) and d['bundle']==setup.BUNDLE and d['modes']==list(setup.MODES),'setup')
    nq,nv,ng = d['shape']
    check(all(type(v) is int and v>0 for v in d['shape']) and nq+nv==91 and len(d['receipts'])==4 and
          all(re.fullmatch('[a-f0-9]{64}',s) for s in d['receipts']) and set(d['pairs'])==set(setup.PAIRS),'structure')
    anchors,starts = {},{}
    for name,(i,j) in setup.PAIRS.items():
        row = d['pairs'][name]
        check(set(row)=={'stages','peak','first_difference','identical_trace','handover_exact',
                         'references','restored_as_source'},'contrast structure')
        for pos,refs,src in zip((i,j),row['references'],row['restored_as_source'],strict=True):
            check(set(refs)=={'tool','feasibility'} and all(type(v) is bool for v in refs.values()) and
                  sum(refs.values())<=1 and anchors.setdefault(pos,refs)==refs and
                  type(src) is bool and starts.setdefault(pos,src)==src,'control reference')
        frames = row['stages']
        check([f['stage'] for f in frames]==w.STAGES,'stage order')
        for f in frames:
            check(set(f)=={'stage','qpos_changed','qvel_changed',*FLAGS,*w.METRICS} and
                  all(type(f[k]) is bool for k in FLAGS) and all(type(f[k]) is float and math.isfinite(f[k])
                  and f[k]>=0 for k in w.METRICS), 'measurement fields')
            check(f['state_exact']==all(f[k] for k in ('time_exact','qpos_exact','qvel_exact')) and
                  f['goal_equal'],'state or goal')
            for key,n in (('qpos',nq),('qvel',nv)):
                count = f[key+'_changed']
                check(type(count) is int and 0<=count<=n and f[key+'_exact']==(count==0),'component count')
            for k in w.METRICS:
                check(not f[k.split('_')[0]+'_exact'] or f[k]==0,'distance on identical component')
        first = {k:next((f['stage'] for f in frames if not f[k]),None) for k in FLAGS}
        check(row['peak']=={k:max(f[k] for f in frames) for k in w.METRICS} and first==row['first_difference']
              and row['identical_trace'] is (not any(first.values())) and
              row['handover_exact'] is frames[-1]['state_exact'],'summary')
        if row['handover_exact']:
            check(anchors[i]==anchors[j],'contradictory exact anchor')
        else:
            check(not any(anchors[i][k] and anchors[j][k] for k in anchors[i]),'same reference but mismatch')
        if d['modes'][i]==d['modes'][j]:
            check((d['receipts'][i]==d['receipts'][j])==row['identical_trace'],'repeat receipt')
    check(d['repeatable'] is all(d['pairs'][k]['identical_trace'] for k in ('on_repeat','off_repeat')),'repeat flag')
    if d['repeatable']:
        check(d['pairs']['first']==d['pairs']['second'],'second contrast')


if __name__=='__main__':
    doc = w.read(HERE/'pilot.json')
    audit(doc)
    print(w.pin(doc),'repeatable:',doc['repeatable'])
    for k,v in doc['pairs'].items():
        print(k,v['first_difference'],v['peak'],v['references'])
