"""Public comparison: 15 proposed mappings, only ten distinct counterfactual physical tapes."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run457 as run
from run457 import a, g, need, canonical, digest, read, source

SEAL = '3d54f447ba35b89e29fde31641ac8c3f6b8291068a784a4cd7c3d85fbc2956d5'
RUNNER = '22bc4db9af0b04da642c392d7fdc83df1921a39e1fac2e2184485f6fb91da1d5'


def opened():
    plain = gzip.decompress((HERE/'treatments.json.gz').read_bytes())
    data = json.loads(plain)
    need((canonical(data)+'\n').encode('ascii')==plain and digest(data)==SEAL,'wrong treatment receipt')
    return data


def detail(signals,role):
    y,z = (a.host.judge(signals,r) for r in (role,role^2))
    def first(g):
        return g['grips'][0]['start'] if g['grips'] else None
    return dict(target_grasp=first(y),other_grasp=first(z),peak_um=y['peak_um'],other_peak_um=z['peak_um'],
                first_hold=y['first_hold'],other_ticks=y['other_ticks'],nominal20=y['nominal20'],
                strict=y['strict'],tolerant=y['tolerant'])


def interval(field,blocks,reference):
    unequal = [i for i,(b,base) in enumerate(zip(blocks,reference,strict=True)) if b[field]!=base[field]]
    return [10*unequal[0]+1,10*unequal[0]+10] if unequal else None


def difference(u,ref,role):
    motion,base = u['motion'],ref['motion']
    states = interval('state',u['blocks'],ref['commitments'])
    raw = interval('contacts',u['blocks'],ref['commitments'])
    signals = next((i for i,(x,y) in enumerate(zip(motion['signals'],base['signals'],strict=True),1) if x!=y),None)
    need((states is None)==(motion['states']==base['states']) and (raw is None)==(motion['raw']==base['raw']),
         'per-block and full-stream commitments disagree')
    return dict(first_state_window=states,first_pose_contact_window=raw,first_signal_tick=signals,
                identical=states is None and raw is None and signals is None,**detail(motion['signals'],role))


def compare(plan,data):
    need(digest(plan)==run.PLAN and source(HERE/'run457.py')==RUNNER and
         set(data)=={'units','plan'} and data['plan']==run.PLAN,'wrong plan')
    _,rows = g.verify(plan)
    out = [dict(model=m,role=j['role'],native=detail(u['motion']['signals'],j['role'])) for m,j,h,u in rows]
    for entry,unit in zip(run.unique(plan),data['units'],strict=True):
        i = entry['index']
        row = rows[i]
        run.check_unit(entry,row,unit)
        out[i][entry['change']['mode']] = difference(unit,row[3],entry['role'])
    # The deadband produced identical command bytes -- do NOT count it a second time.
    need(all(plan['entries'][3*i]['key']==plan['entries'][3*i+1]['key'] for i in range(5)) and
         all(set(x)=={'model','role','native','sign','reverse'} for x in out),'wrong aliases')
    summary = {}
    for mode in ['native','sign','reverse']:
        items = [x[mode] for x in out]
        fields = ('strict','tolerant','nominal20')
        stats = {k:sum(bool(item[k]) for item in items) for k in fields}
        stats.update({k:sum(item[k] is not None for item in items) for k in ('target_grasp','other_grasp','first_hold')})
        if mode!='native':
            stats['same_physics'] = sum(x['identical'] for x in items)
            stats['same_signal'] = sum(x['first_signal_tick'] is None for x in items)
            for key in ('target_grasp','other_grasp','nominal20','strict'):
                def counted(y):
                    return int(y[key] is not None if key.endswith('grasp') else y[key])
                stats[key+'_pairs'] = dict(Counter(f"{counted(x['native'])}{counted(x[mode])}" for x in out))
        summary[mode] = stats
    return dict(receipt=digest(data),plan=run.PLAN,starts=1,source_runs=len(rows),treatments=len(data['units']),
                aliased_nearest3=5,additional_policy_calls=0,summary=summary,rows=out)


if __name__=='__main__':
    answer = compare(read(HERE/'plan.json'),opened())
    print(canonical(answer))
    print('summary',digest(answer))
