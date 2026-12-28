"""Schedule one physical control per direction and accepted start, never one per camera."""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-224-atlas-two-bins'))
import audit224 as source
from audit224 import gate, bins, read, save, need, encode, sha
sys.path.insert(0,str(HERE.parent/'codex-189-atlas-low-robot-witness'))
import run189 as r
from run189 import w, bank
import vla_diag_atlas_two_bin_score as judge

SCHEMA = 'atlas-two-bin-witness-v1'


def schedule():
    for name,pin in r.LOCK.items():
        need(sha((r.OLD/name).read_bytes().replace(b'\r\n',b'\n'))==pin,'changed geometry controller')
    packets = source.admitted()
    need(len(packets)==60 and [t['slot'] for t in packets[:2]]==[0,1] and w.STEPS==judge.HORIZON==560 and
         tuple(w.pc.ATOMS)==judge.ATOMS and bins.BRANCHES==w.BRANCHES, 'admissions or controller drift')
    jobs = []
    for item in packets:
        scene = gate.scene(item['slot'])
        need(scene.id==item['scene'] and scene.objects[2:4]==('wooden_tray','basket'), 'wrong scene')
        for idx,(goal,task) in enumerate(zip(bins.BRANCHES,item['tasks'],strict=True)):
            m,text = scene.compile(0,goal)
            cpu = item['proof']['cpu'][idx]['state']
            gpu = item['proof']['gpu'][idx]
            need(sha(text.encode())==task['bddl_sha256'] and task=={k:m[k] for k in task} and
                 cpu['end']==gpu['end'] and cpu['trace']==gpu['trace'], 'mismatched admission')
            key = sha(encode([SCHEMA,w.RULE,w.pc.VERSION,m['request_id'],task['bddl_sha256'],cpu['trace'],cpu['end'],560]))
            jobs.append(dict(key=key,slot=item['slot'],scene=scene.id,start=m['start_id'],seed=m['seed'],goal=goal,
                             request=m['request_id'],semantic=m['semantic_id'],bddl=m['bddl_sha256'],
                             end=cpu['end'],trace=cpu['trace'],admission=sha(encode(item))))
    before = [j for folder in ('codex-189-atlas-low-robot-witness','codex-221-atlas-shared-receiver')
              for j in read(HERE.parent/folder/'plan.json')['jobs']]
    for k in ('key','request','bddl'):
        ids = {j[k] for j in jobs}
        need(len(ids)==120 and not ids & {v[k] for v in before}, 'reused or duplicate '+k)
    for k,n in (('scene',60),('trace',60),('semantic',90)):
        need(len({j[k] for j in jobs})==n, 'wrong '+k+' count')
    return dict(schema=SCHEMA,source=source.PINS,controller=sha(encode(r.LOCK)),steps=560,hz=20,pilot=4,jobs=jobs)


@lru_cache(None)
def locked():
    data = read(HERE/'plan.json')
    need(encode(data)==encode(schedule()), 'roster drift')
    return data['jobs'],sha(encode(data))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    if ap.parse_args().freeze:
        save(HERE/'plan.json',schedule())
    jobs,pin = locked()
    print(pin,len(jobs))
