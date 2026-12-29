"""Verify public receipts in their scheduled order. Never compute a partial result."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_precision as quality
from vla_diag_rua_followup import need, read, digest, valid, unique

PLAN = 'a62e0c0935c58987cfe63a0346d4e545fa19f2495dd9fe60d93d1b3333b1abb4'
TAPES = 'ee5a16cadc0738fef8f497e852e82870372887eb32eeac245b59f194ca1c6c21'
CONTROL = '914fa278f947455c8013ebab20d7de1425d7509440a69281ce0ec398995a7598'
PILOT = '42139322f60b692f0d2cdd4ce2e2c6737cc2cc967fdaa7c1bd7f2741a14ea3fc'
MODES = ('f32','q127','q7')
SOURCES = ('tbd','molmo')
PARTS = ('control','pilot',*(f'shard{i}' for i in range(6)))


def roster():
    plan = read(HERE/'plan.json')
    motion = read(HERE/'tapes.json')
    need(digest(plan)==PLAN and digest(motion)==plan['tapes']==TAPES,'source signature')
    group = plan['groups']
    need(len(group)==len({g['reset'] for g in group})==63 and len(motion)==126,'incorrect coverage')
    entries,keys = [],set()
    for g in group:
        for who,row in zip(SOURCES,g['rows'],strict=True):
            t = motion[len(entries)]
            need(t['source']==row['source']==who and t['slot']==row['slot'],'wrong source')
            for m in MODES[1:]:
                expected = digest(dict(schema='rua-suffix-actions-v1',reset=g['reset'],goal=g['goal'],
                                       commands=t[m],ticks=280))
                need(row['keys'][m]==expected and expected not in keys,'non-unique motion')
                keys.add(expected)
            entries.append((g['goal'],row,t))
    need([row['slot'] for _,row,_ in entries]==sorted(set(range(136))-set(plan['excluded'])),'wrong slots')
    return entries


def indices(phase):
    need(phase in PARTS,'unknown batch')
    if phase in ('control','pilot'):
        return [(i,m) for i in (0,1) for m in (MODES[:1] if phase=='control' else MODES[1:])]
    return [(i,m) for i in range(2,126) if (i//2-1)%6==int(phase[-1]) for m in MODES]


def verify(item,mode,rec):
    goal,row,t = item
    identity = mode=='f32'
    key = digest(['identity-check-252',row['physical']]) if identity else row['keys'][mode]
    tag = dict(plan=PLAN,key=key,slot=row['slot'],mode=mode,parent=row['parent'])
    need(set(rec)=={'ticket','physical','prefix','wire','change','replay'} and
         digest(rec['ticket'])==digest(tag) and rec['prefix']==t['states'],'unregistered receipt or prefix')
    p = rec['physical']
    need(digest(p)==rec['replay'] and (not identity or rec['replay']==row['physical']) and
         p['commands_sha256']==t['original' if identity else mode] and valid(p['states_sha256']) and valid(p['end'])
         and p['actuation'] is None and p['endpoint']['language'] is None,'physical or command mismatch')
    need(p['process']['terminal']['goal_maintained'] is p['endpoint']['predicates'][goal],'goal mismatch')
    quality.channel(mode,rec['wire'],rec['change'])
    quality.events(p['process'])


def same_start(triple):
    need(set(triple)==set(MODES),'missing precision')
    ref = triple['f32']['physical']
    for m in MODES[1:]:
        record = triple[m]
        p,c = record['physical'],record['change']
        need(ref['pretrigger']==p['pretrigger'] and (ref['end']!=p['end']) is c['different_end'] and
             (ref['states_sha256']!=p['states_sha256'])==(c['different_states']>0),'different start or terminal')
        a,b = ref['process'],p['process']
        need(a['close_segments']==b['close_segments'] and set(a['stable_grips'])==set(b['stable_grips']),
             'gripper or target drift')
        stop = c['first_state'] if c['first_state'] is not None else 281
        for field in ['touch_first','grasp_first','goal_first','strict_first','relaxed_first']:
            x,y = a['terminal'][field],b['terminal'][field]
            need(x==y or all(t is None or t>=stop for t in (x,y)),'event changed before state')
        need([[v for v in series if v<stop] for series in a['stable_grips'].values()]==
             [[v for v in series if v<stop] for series in b['stable_grips'].values()], 'grip prefix mismatch')


def accepted(directory,shards):
    pins = [CONTROL,PILOT,*shards]
    need(len(pins)<=len(PARTS) and all(map(valid,pins)) and len(pins)==len(set(pins)),'invalid pins')
    files = [f for f in directory.iterdir() if f.name.lower().endswith('.json.gz')]
    need({f.name for f in files}=={k+'.json.gz' for k in PARTS[:len(pins)]} and
         all(f.is_file() and not f.is_symlink() for f in files),'unexpected, missing, or indirect receipt')
    entries = roster()
    triples = {}
    for phase,stamp in zip(PARTS[:len(pins)],pins,strict=True):
        raw = gzip.decompress((directory/(phase+'.json.gz')).read_bytes())
        records = json.loads(raw,object_pairs_hook=unique)
        need(type(records) is list and digest(records)==stamp,'wrong receipt pin')
        for (i,mode),rec in zip(indices(phase),records,strict=True):
            verify(entries[i],mode,rec)
            pair = triples.setdefault(i,{})
            need(mode not in pair,'duplicate mode')
            pair[mode] = rec
    need(all(i^1 in triples for i in triples),'missing partner')
    for pair in triples.values():
        same_start(pair)
    return triples


def coverage(directory,shards):
    verified = accepted(directory,shards)
    return dict(starts=len(verified)//2,controls=len(verified),quantized=2*len(verified),
                missing_quantized=252-2*len(verified),receipts=digest([CONTROL,PILOT,*shards]),score=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--shard',action='append',default=[],help='Repeat in order with each registered shard SHA-256')
    print(json.dumps(coverage(HERE,cli.parse_args().shard),sort_keys=True))
