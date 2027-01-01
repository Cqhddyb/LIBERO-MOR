"""One independently recovered four-instruction native pilot. No policy, GPU or physics."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence446 as e
from evidence446 import a, canonical, digest, need, pilot

SEAL = '8db0196accdd5c50420f5e366213454797adbfb969ecab64bd4ee072e79db184'


def recount(data,doc):
    cat,plan = data
    need(digest(plan)==pilot.PIN and digest(doc)==SEAL,'wrong plan or pilot evidence')
    rows = e.assess(data,'tbd','pilot',doc)
    need([r['role'] for r in rows]==[0,1,2,3] and {r['quartet'] for r in rows}=={'438-00'},'wrong pilot')
    report = a.summary(rows)
    detail = []
    for row,u in zip(rows,doc['units'],strict=True):
        role = row['role']
        obs = u['motion']['signals']
        alternative = a.host.judge(obs,role^2)
        g = row['grade']
        need(row['opposite_grasp']==bool(alternative['grips']),'other object disagreement')
        need(row['clock']['calls']==24 and row['clock']['unused']==8,'inconsistent 12-tick delivery')
        detail.append(dict(role=role,instruction=a.task.generate(cat['starts'][0]['index'],role)[0]['instruction'],
                           first_grasp=row['first_grasp'],target_touched=row['touched'],target_loaded=row['loaded'],
                           nominal20=g['nominal20'],strict=g['strict'],tolerant=g['tolerant'],
                           target_grips=g['grips'],target_peak_um=g['peak_um'],other_contact_ticks=g['other_ticks'],
                           alternative_grips=alternative['grips'],alternative_peak_um=alternative['peak_um'],
                           clock=row['clock']))
    return dict(model='TBD-VLA',protocol=a.PROTOCOL,evidence=SEAL,post_exit_readback=True,
                requests=4,starts=1,rows=detail,summary=report,paired_score=None,rest_authorized=False)


if __name__=='__main__':
    doc = recount(a.design(),a.opened('tbd','pilot'))
    print(canonical(doc))
    print(digest(doc))
