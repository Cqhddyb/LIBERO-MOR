"""Input-only exclusion receipt. Run at repository root. Never import the simulator."""
from hashlib import sha256
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-339-rua-visual-handover'))
import qualify339 as q
from qualify339 import roster as r, require, encode, valid

LIMITS = {'drift_mm':25, 'tilt_deg':20, 'slot_mm':35}
LAYOUTS = (0, 2)


def sources():
    return {k:r.load(k,v) for k,v in r.SOURCES.items()}


def geometry(row, bodies):
    """Return the specific bodies that trigger each AT02d exclusion, in gate order."""
    require(set(row) == {'start_id','trace','end','hits','not_nearest',*LIMITS}, 'geometry fields')
    failures = {}
    for k, limit in LIMITS.items():
        values = row[k]
        require(len(values)==5 and all(type(x) is float and math.isfinite(x) and x>=0 for x in values)
                and (k!='tilt_deg' or max(values)<=180), k)
        if max(values)>limit:
            failures[k] = {b:x for b,x in zip(bodies,values,strict=True) if x>limit}
    wrong = row['not_nearest']
    require(wrong==sorted(set(wrong)) and all(type(x) is int and 0<=x<5 for x in wrong), 'slot identity')
    if wrong:
        failures['not_nearest'] = [bodies[x] for x in wrong]
    hits = row['hits']
    require(len(hits)==5 and all(type(x) is int and x>=0 for x in hits) and sum(hits)<=96**2, 'ray hits')
    if min(hits[:4])<12:
        failures['sightline'] = {b:x for b,x in zip(bodies[:4],hits[:4],strict=True) if x<12}
    return failures


def index(rows):
    items = {v['start_id']:v for v in rows}
    require(len(rows)==len(items)==900, 'missing or repeated start')
    return items


def audit(data):
    old, jobs, fit = r.screen(), q.schedule(), q.frozen()
    scenes = r.atlas.SCENES
    motion = scenes[old['donor']].objects[:2]
    visual = sorted({obj for key in q.TRAIN for obj in scenes[jobs[key]['scene']].objects[:2]})
    remaining = [i for i,obj in enumerate(r.atlas.TARGETS[:7]) if obj not in {*motion,*visual}]
    require(remaining==[3,5], 'training exposure changed')
    s = r.scene(*remaining)
    previous = {j['request_id'] for j in old['requests'].values()} | {j['request'] for j in jobs.values()}
    require(len(previous)==14, 'prior request overlap')
    resets = index(data['reset']['rows']+data['census']['new_pairs'])
    views = index(data['sightlines']['rows'])
    summary = data['sightlines']['summary']
    starts, requests = [], []
    for i in LAYOUTS:
        sid = s.start(i)['start_id']
        pair, view = resets[sid]['branches'], views[sid]
        require(r.eligible(pair), 'not the two matching late-stable branches')
        state = pair[0]
        require(all(valid(state[k]) and state[k]==view[k] for k in ('trace','end')), 'unbound geometry')
        reasons = geometry(view,s.objects)
        require(list(reasons)==summary['failures'].get(sid,[]) and
                (not reasons)==(i in summary['screened_indices'][s.id]), '031 selection disagrees')
        require(reasons, 'not an exclusion-only receipt')
        starts.append(dict(start_id=sid, late=state, violations=reasons, hits=view['hits']))
        for goal in ('ap','ar'):
            m, text = s.compile(i,goal)
            require(m['start_id']==sid and m['bddl_sha256']==sha256(text.encode()).hexdigest(), 'generator drift')
            requests.append({k:m[k] for k in ('start_id','request_id','seed','instruction','bddl_sha256')})
    keys = {j['request_id'] for j in requests}
    require(len(keys)==4 and not keys & previous and len({j['seed'] for j in requests})==2, 'overlap')
    return dict(schema='unseen-pair-input-exclusion-v1', sources=r.SOURCES, scene=s.id, bodies=list(s.objects),
                motion=dict(fit=q.prior.FIT,objects=list(motion)), vision=dict(fit=q.FIT,model=fit['model'],objects=visual),
                starts=starts, excluded=requests, overlap_with_338_339=[], admitted=0, issued=0, success_rate=None)


if __name__=='__main__':
    out = audit(sources())
    require(encode(out)==encode(q.read(HERE/'exclusions.json')), 'receipt changed')
    print(q.pin(out), '2 resets excluded; 4 requests excluded; 0 issued; SR undefined')
