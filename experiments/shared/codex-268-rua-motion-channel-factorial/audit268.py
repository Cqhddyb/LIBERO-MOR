"""Check registered controls against complete historical receipts; no score on pilot data."""
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-252-rua-learned-command-fidelity'
sys.path.insert(0,str(OLD))
import card252 as card
import audit252 as old
from audit252 import digest,need,quality,read,valid

PLAN = '10e4f5c03579691ef5188ec435697ae5e398148442784066af7571ada8647ad5'
PILOT = '8c8a15b3aa671ef32227e2ecf498e2a7b3d7de6e42ffe15ab37b00f0c83f7a89'
REST = '2bab5c2cdb15cb18ef792d99a0b381d97301cfd04d4b67ef81ea45e1aa254e5a'


def load(name,key):
    path = HERE/name
    need(path.is_file() and not path.is_symlink() and valid(key),'missing source or pin')
    raw = gzip.decompress(path.read_bytes())
    obj = json.loads(raw,object_pairs_hook=old.unique)
    need(raw.endswith(b'\n') and digest(obj)==sha256(raw[:-1]).hexdigest()==key,'receipt bytes changed')
    return obj


def bind(jobs,entries):
    before = read(OLD/'plan.json')
    need(digest(before)==old.PLAN and len(jobs)==504 and len(entries)==126,'length or assignment')
    known = {t[m] for _,_,t in entries for m in ('original','q127','q7')}
    for i,j in enumerate(jobs):
        row = i//4
        group = before['groups'][row//2]
        goal,source,tape = entries[row]
        x = j['commands']
        key = digest(dict(schema='rua-suffix-actions-v1',reset=group['reset'],goal=goal,commands=x,ticks=280))
        expected = dict(index=i,row=row,slot=tape['slot'],axis=('xyz','rot')[i%2],mode=('q127','q7')[i%4//2],
                        source=source['source'],parent=source['parent'],commands=x,key=key)
        need(digest(j)==digest(expected) and valid(x) and x not in known,'duplicate or swapped motion')
        known.add(x)


def item(j,t,entry):
    goal,row,original = entry
    p = t['physical']
    need(set(t)=={'ticket','prefix','wire','change','replay','physical'} and
         digest(t['ticket'])==digest(dict(index=j['index'],key=j['key'],plan=PLAN)) and
         t['prefix']==original['states'] and t['replay']==digest(p) and p['commands_sha256']==j['commands'] and
         valid(p['states_sha256']) and valid(p['end']) and p['actuation'] is None and p['endpoint']['language'] is None,
         'source or motion mismatch')
    need(p['endpoint']['predicates'][goal] is p['process']['terminal']['goal_maintained'],'wrong endpoint')
    w = t['wire']
    quality.channel(j['mode'],w,t['change'])
    need(w['changed_values']<=w['changed_ticks']*3 and w['changed_values']+w['signed_zero']<=480,'too many edits')
    quality.events(p['process'])


def recompose(xyz,rot,both):
    a,b,c = (v['wire'] for v in (xyz,rot,both))
    for field in ('changed_values','signed_zero'):
        need(a[field]+b[field]==c[field],'disjoint residual count')
    for field in ('first','first_wire'):
        need(min((v[field] for v in (a,b) if v[field] is not None),default=None)==c[field],'onset drift')
    need(math.isclose(a['squared']+b['squared'],c['squared'],rel_tol=1e-12,abs_tol=1e-15) and
         max(a['max_abs'],b['max_abs'])==c['max_abs'] and
         max(a['changed_ticks'],b['changed_ticks'])<=c['changed_ticks']<=a['changed_ticks']+b['changed_ticks'],
         'motion residuals do not recompose')


def checked(rows):
    jobs = load('plan.json.gz',PLAN)['jobs']
    entries = old.roster()
    bind(jobs,entries)
    original = old.accepted(OLD,card.SHARDS)
    need(len(rows) in (8,504),'partial batch')
    values = {}
    for j,t in zip(jobs[:len(rows)],rows,strict=True):
        item(j,t,entries[j['row']])
        values.setdefault(j['row'],{})[j['axis'],j['mode']] = t
    for i,group in values.items():
        ref = original[i]
        for axis in ('xyz','rot'):
            old.same_start(dict(f32=ref['f32'],q127=group[axis,'q127'],q7=group[axis,'q7']))
        for m in ('q127','q7'):
            recompose(group['xyz',m],group['rot',m],ref[m])
    return entries,original,values


def receipts():
    data = load('pilot.json.gz',PILOT)
    need(type(data) is list and len(data)==8,'changed pilot size')
    if REST is not None:
        extra = load('rest.json.gz',REST)
        need(type(extra) is list and len(extra)==496,'incomplete remainder')
        data += extra
    else:
        need(not (HERE/'rest.json.gz').exists(),'unverified remainder')
    return data


if __name__=='__main__':
    data = receipts()
    _,_,group = checked(data)
    print(json.dumps(dict(n=len(data),starts=len(group)//2,receipts=digest(data),score=None),sort_keys=True))
