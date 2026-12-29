"""Check the three fixed branches, binding timing to the original opening, not the judge."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-279-rua-early-return'))
import audit279 as parent
from audit279 import digest,need,quality,old,read,valid

PLAN = 'd3de706418ec788712eb75c6da9698b32376a5ec424677cae1ca830df220f640'
PILOT = '52ce22d8bab56bbcbac04df4e71d9563a2fb7fd77babdc3707119b26a4c8e056'
REST = 'f8129161e9edc28bf40304a5a4f2d8448ba1183590c527352b576fac77dad08e'


def load(stem,stamp):
    path = HERE/(stem+'.json.gz')
    need(valid(stamp) and path.is_file() and not path.is_symlink(),'missing source')
    raw = gzip.decompress(path.read_bytes())
    data = json.loads(raw,object_pairs_hook=old.unique)
    need(raw.endswith(b'\n') and digest(data)==sha256(raw[:-1]).hexdigest()==stamp,'changed content')
    return data


def bind(plan,earlier,base):
    need(digest(plan)==PLAN and plan['parent']==digest(earlier)==parent.PLAN and plan['delay']==20 and
         plan['hz']==20 and plan['steps']==280 and len(plan['paths'])==126,'changed protocol')
    starts = read(parent.OLD/'plan.json')['groups']
    used = {t[k] for _,_,t in old.roster() for k in ('original','q127','q7')}
    used.update(v['commands'] for v in earlier['paths'])
    used.update(v['commands'] for v in parent.axes.load('plan.json.gz',parent.axes.PLAN)['jobs'])
    jobs,lead = {},{}
    for i,(j,k) in enumerate(zip(plan['paths'],earlier['paths'][::2],strict=True)):
        need(all(k[f]==j[f] for f in ('row','source','parent','slot')) and i==j['row'] and
             all(valid(j[f]) for f in ('commands','states','prefix','gripper')) and
             k['mode']=='command' and j['opening']==k['trigger'],'different input')
        opened = j['opening']
        due = opened+20 if opened is not None and opened<=260 else None
        need(j['trigger']==due,'delayed boundary')
        if due in (None,280):
            need('key' not in j and j['reuse']==digest(base[i]) and j['states']==base[i]['states_sha256'] and
                 j['prefix']==j['commands']==base[i]['commands_sha256'],'changed continuation')
        else:
            start = starts[i//2]
            key = digest(dict(schema='rua-suffix-actions-v1',reset=start['reset'],goal=start['goal'],
                              commands=j['commands'],ticks=280))
            need(j['key']==key and key not in jobs and j['commands'] not in used and 'reuse' not in j,'reused action')
            used.add(j['commands'])
            jobs[key] = j
            lead.setdefault(j['source'],key)
    need(len(jobs)==102 and len(lead)==2 and sorted(jobs,key=lambda k:k not in lead.values())==plan['order'],
         'changed job sequence')
    return [jobs[k] for k in plan['order']]


def validate(i,j,t,ref,goal):
    tick = j['trigger']
    host = dict(skill=tick,direct=280-tick,stale_refused=True,opening=j['opening'],continued=20,
                event=dict(start=0,limit=280,end=tick,remaining=280-tick,returned=True,can_act=True,reason='completed'))
    p = t['physical']
    need(set(t)=={'ticket','physical','host','first_state_change','prefix','replay'} and
         digest(t['ticket'])==digest(dict(plan=PLAN,index=i,key=j['key'])) and digest(t['host'])==digest(host)
         and tick==j['opening']+20 and t['prefix']==j['states'] and t['replay']==digest(p) and
         p['commands_sha256']==j['commands'] and valid(p['end']) and valid(p['states_sha256']) and
         p['endpoint']['language'] is p['actuation'] is None,'invalid authority or result')
    change = t['first_state_change']
    need((change is None)==(p['states_sha256']==ref['states_sha256']) and
         (change is None or type(change) is int and tick<change<=280) and
         (change is not None or p['end']==ref['end']) and ref['pretrigger']==p['pretrigger'],'changed prefix')
    a,b = ref['process'],p['process']
    quality.events(b)
    need(p['endpoint']['predicates'][goal] is b['terminal']['goal_maintained'],'wrong goal')
    for field in ('strict_first','touch_first','grasp_first','goal_first','relaxed_first'):
        x,y = a['terminal'][field],b['terminal'][field]
        need(x==y or all(t is None or t>tick for t in (x,y)),'event before intervention')
    def prefix(proc):
        return {k:[n for n in series if n<=tick] for k,series in
                dict(proc['stable_grips'],closing=proc['close_segments']).items()}
    need(prefix(a)==prefix(b),'inconsistent grip history')
    return p


def evidence():
    earlier,base,active,_ = parent.evidence()
    plan = load('plan',PLAN)
    jobs = bind(plan,earlier,base)
    records = load('pilot',PILOT)
    need(len(records)==2,'missing pilot')
    if REST is not None:
        records += load('rest',REST)
        need(len(records)==102,'incomplete remainder')
    else:
        need(not (HERE/'rest.json.gz').exists(),'unverified remainder')
    entries = old.roster()
    late = {}
    for i,t in enumerate(records):
        j = jobs[i]
        late[j['key']] = validate(i,j,t,base[j['row']],entries[j['row']][0])
    need(len(late)==102,'partial results not scored')
    result = {}
    for p,q in zip(earlier['paths'][::2],plan['paths'],strict=True):
        ref = base[q['row']]
        early = active[p['key']] if 'key' in p else ref
        delayed = late[q['key']] if 'key' in q else ref
        result.setdefault(q['source'],[]).append((q,ref,early,delayed))
    return result,digest(records)


if __name__=='__main__':
    groups,stamp = evidence()
    print(stamp,{k:len(v) for k,v in groups.items()})
