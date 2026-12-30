"""Offline check. The original requests and applied actions stay with the trusted organizer."""
from functools import lru_cache
from hashlib import sha256
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-319-rua-tabletop-controls'))
import read319 as parent
from read319 import pin, need, read, score, card
import vla_diag_rua_block_fidelity as study

SOURCE = '9075439d3e31522cf46ae7d99f0bde9a5c9b5b372d91836e1d18890f6fe50d04'
VERSION = 'atlas-post-return-command-fidelity-v1'


@lru_cache(None)
def originals():
    rows = read(parent.HERE/'pilot.json.gz')
    need(pin(rows)==SOURCE and len(rows)==32,'different original pilot')
    parent.report('pilot',parent.PILOT,rows)
    return rows


def protocol():
    script = Path(study.__file__)
    files = [Path(__file__),HERE/'host325.py',script,script.with_name('vla_diag_rua_command_codec.py')]
    return pin({p.name:sha256(p.read_bytes().replace(b'\r\n',b'\n')).hexdigest() for p in files})


def identity(i,commands):
    t = originals()[i]['ticket']
    return pin([t['scene'],t['reset'],t['branch'],commands[-1]])


def conditions():
    return [(mode,code,i) for mode in study.MODES for code in study.ORDER[1:] for i in range(32)]


def residual(d,limit,enabled):
    need(set(d)=={'changed_ticks','first','changed_values','max_abs','squared'},'incomplete error summary')
    n,v,x,s = [d[k] for k in ('changed_ticks','changed_values','max_abs','squared')]
    need(type(n) is type(v) is int and 0<=n<=280 and n<=v<=6*n and
         all(type(z) is float and math.isfinite(z) and z>=0 for z in (x,s)),'invalid error counts')
    need((not n and d['first'] is None and x==s==0) or (enabled and n and type(d['first']) is int and
         1<=d['first']<=281-n and 0<x<=0.5/limit+1e-7 and x*x<=s<=v*x*x+1e-10),'impossible error')


def schedule(assignments):
    """Commit each distinct physical stream once, including aliases of original references."""
    original = originals()
    keys = {identity(i,r['physical']['commands']):('source',i) for i,r in enumerate(original)}
    need(len(keys)==32 and len(assignments)==192,'different controls')
    fresh,lookup,blocks = [],{},{}
    for (mode,code,i),a in zip(conditions(),assignments,strict=True):
        old = original[i]['physical']
        need(set(a)=={'mode','code','index','commands','error'} and type(a['index']) is int and
             (a['mode'],a['code'],a['index'])==(mode,code,i),'unmatched assignment')
        c = a['commands']
        need(type(c) is list and len(c)==3 and all(map(score.valid,c)) and c[0]==old['commands'][0] and len(a['error'])==2,
             'unexpected prefix')
        for k,d in enumerate(a['error']):
            on = code[k]=='1'
            residual(d,127 if mode=='q127' else 7,on)
            if not on or old['modes'][k+1]!='move':
                need(not d['changed_ticks'],'motion error in an unchanged block')
                if c[k]==old['commands'][k]:
                    need(c[k+1]==old['commands'][k+1],'inactive block was altered')
            if c[k+1]==old['commands'][k+1]:
                need(not d['changed_ticks'],'reported error on identical bytes')
            # Code 11 must induce exactly the same two local changes as 10 and 01.
            key = mode,i,k,on
            need(blocks.setdefault(key,d)==d,'coupled channel errors')
        if code=='11':
            need(c[1]==lookup[mode,'10',i]['commands'][1],'future treatment affected A')
            if c[1]==old['commands'][1]:
                need(c==lookup[mode,'01',i]['commands'],'different B on an identical A')
        key = identity(i,c)
        if key not in keys:
            keys[key] = ('fresh',len(fresh))
            fresh.append(dict(key=key,assignment=pin(a),index=i))
        lookup[mode,code,i] = dict(commands=c,ref=keys[key])
    plan = dict(version=VERSION,protocol=protocol(),parent=SOURCE,assignments=assignments,jobs=fresh,
                workers=8,hz=20,ends=list(score.ENDS))
    return plan,lookup


def same_before(old,new,n):
    keys = ('states','commands','events','modes','ends')
    need(all(old[k][:n]==new[k][:n] for k in keys) and
         score.segment(old['streams'],280*n)==score.segment(new['streams'],280*n),'pre-intervention drift')


def check(plan,rows):
    rebuilt,lookup = schedule(plan['assignments'])
    need(pin(rebuilt)==pin(plan) and len(plan['jobs'])==len(rows),'different plan or missing outcomes')
    source = originals()
    for job,r in zip(plan['jobs'],rows,strict=True):
        old = source[job['index']]
        need(set(r)=={'job','result'} and pin(r['job'])==pin(job),'misbound replay')
        t = old['ticket']
        score.verify(t,r['result'],card.names(t['scene']),old['physical'])
        need(identity(job['index'],r['result']['physical']['commands'])==job['key'],'wrong execution')
    def arm(mode,code,i):
        bound = lookup[mode,code,i]
        kind,j = bound['ref']
        row = source[j] if kind=='source' else rows[j]['result']
        old,d = source[i],row['physical']
        need(row['ticket']==old['ticket'] and d['commands']==bound['commands'] and
             d['modes']==old['physical']['modes'],'action or mode mismatch')
        same_before(old['physical'],d,2 if code=='01' else 1)
        return row
    def delta(mode):
        stats = {}
        for k,code in enumerate(('10','01')):
            ds = [a['error'][k] for a in plan['assignments'] if a['mode']==mode and a['code']==code]
            stats[code] = dict(blocks=len(ds),unchanged=sum(not d['changed_ticks'] for d in ds),
                          max_abs=max(d['max_abs'] for d in ds),
                          **{name:sum(d[name] for d in ds) for name in ('changed_ticks','changed_values','squared')})
        return stats
    results = {}
    for mode in study.MODES:
        tables = {'00':card.grid(source)}
        first = None
        for code in study.ORDER[1:]:
            group = [arm(mode,code,i) for i in range(32)]
            if code=='10':
                first = group
            if code=='11':
                for a,b in zip(first,group,strict=True):
                    same_before(a['physical'],b['physical'],2)
            tables[code] = card.grid(group)
            parent.independent(group,tables[code])
        results[mode] = dict(errors=delta(mode),**study.compare(tables))
    return dict(version=VERSION,plan=pin(plan),ledger=pin(rows),originals=32,assignments=len(lookup),
                original_aliases=sum(v['ref'][0]=='source' for v in lookup.values()),
                new_episodes=len(rows),new_ticks_per_pass=840*len(rows),model_calls=0,results=results)


if __name__=='__main__':
    need(sys.argv[1:] in (['plan'],['verify']),'expected plan or verify')
    plan = read(HERE/'plan.json.gz')
    need(pin(plan)==pin(schedule(plan['assignments'])[0]),'invalid plan')
    print(pin(plan),len(plan['jobs']))
    if sys.argv[1]=='verify':
        report = check(plan,read(HERE/'receipts.json.gz'))
        need(pin(report)==pin(read(HERE/'card.json')),'different published card')
        print(pin(report),report['ledger'],report['new_episodes'])
