"""Readout of host reproducibility with an open-gripper movement and no actor.

The public verifier requires no simulator. Never extract a participant score from
these probes. A changed packet is a measurement, not a reason to select a frame.
"""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import packet_channels333 as pc
from packet_channels333 import oc, pin, require, valid
from reset333 import encode, read, save

LABELS = ('130p','132p','230p','232p')
MODES = ('S1','D1','D2','S2')
VERSION = 'host-double-read-v1'
OLD = HERE.parent/'codex-339-rua-visual-handover'
HISTORY = 'e45d44eae6990b7d5fdcf72b8b106da0aa9c0487899e7d6f84f67fca0d90379a'
ROSTER = '422099e182672185c39cc7cd986bf2f7b4f1bf27d0f0c92b9ec1745e4065bbdd'
REJECTED = '4264d7ea43479bc1755c46139ff6abf42f6de9d826f2f53c5c8b385cca3eb221'


def exercise():
    tape = np.zeros((280,7),dtype='<f4')
    tape[:,6] = -1
    for b in range(28):
        tape[10*b:10*b+10,b//2%2] = (1 if b%2==0 else -1)/32
    return tape


def digest(path):
    return sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()


def load(path):
    import json
    def unique(items):
        obj = dict(items)
        require(len(obj)==len(items),'duplicate JSON key')
        return obj
    with gzip.open(path,'rb') as f:
        return json.load(f,object_pairs_hook=unique)


@lru_cache(maxsize=1)
def anchors():
    src = read(OLD/'motor-plan.json')
    hist = read(OLD/'motor-starts.json')
    require(pin(src)==ROSTER and pin(hist)==HISTORY,'different scene sources')
    return {t:(src['requests'][t],hist['starts'][t]) for t in LABELS}


@lru_cache(maxsize=1)
def plan():
    import vla_diag_atlas as atlas
    tape = exercise()
    command = sha256(tape.tobytes()).hexdigest()
    prior = [load(OLD/f'rejected-{i}.json.gz') for i in (1,2)]
    rows = prior[0]['records']+prior[1]['records']
    require({k:v for k,v in prior[0].items() if k!='records'}=={k:v for k,v in prior[1].items() if k!='records'}
            and pin(dict(prior[0],records=rows))==REJECTED and len(rows)==64 and
            all(r['wire']['rows'][0]['applied'][0]!=sha256(tape[0].tobytes()).hexdigest() for r in rows),
            'not a distinct actuator exercise')
    jobs = []
    for i,(label,(task,reference)) in enumerate(anchors().items()):
        meta,bddl = atlas.SCENES[task['scene']].compile(task['layout'],task['goal'])
        require(task['goal']=='ap' and task['target']==label[0] and task['layout']==int(label[2]) and task['gate'] is False and
                pin(meta['instruction'])==task['instruction'] and sha256(bddl.encode()).hexdigest()==task['bddl'] and
                meta['request_id']==task['request'] and task['seed']==meta['seed'] and
                encode(task['state'])==encode(reference['reset']), 'request mismatch')
        for mode in (MODES if i%2==0 else ('D1','S1','S2','D2')):
            config = dict(label=label,mode=mode,seed=task['seed'],reads=1+int(mode[0]=='D'),
                          instruction=sha256(meta['instruction'].encode()).hexdigest(),start=pin(reference))
            jobs.append(dict(**config,id=label+mode,key=pin([VERSION,command,config])))
    require(len({j['key'] for j in jobs})==16 and not {r['wire']['key'] for r in rows}&{j['key'] for j in jobs},
            'reused trial')
    return dict(schema=VERSION,history=HISTORY,roster=ROSTER,command=command,jobs=jobs,
                code={k:digest(HERE/k) for k in ('readbacks333.py','collect_readbacks333.py','packet_channels333.py',
                                                 'reset333.py','reset_j2_333.py')})


def pixels(a,b):
    """Only extrema and counts leave the same-tick capture site."""
    left,right = (np.frombuffer(x,dtype=np.uint8).reshape(256*256,3) for x in (a,b))
    delta = np.abs(left.astype(np.int16)-right)
    return dict(changed=int(np.any(delta,axis=1).sum()),max_abs=int(delta.max()),sum_abs=int(delta.sum()))


def checked_pair(group,job,expected,state):
    require(type(group) is dict and set(group)=={'samples','delta','tick','state'} and type(group['samples']) is list
            and group['state']==state and len(group['samples'])==expected, 'wrong observation group')
    for shot in group['samples']:
        require(type(shot) is dict and set(shot)=={'packet','channels','camera_ns'} and
                type(shot['camera_ns']) is int and shot['camera_ns']>0, 'camera record')
        pc.verify_parts(shot['packet'],shot['channels'])
        require(shot['channels']['instruction']==job['instruction'], 'wrong text')
    if expected==1:
        require(group['delta'] is None,'unexpected second image')
        return
    a,b = group['samples']
    require(type(group['delta']) is dict and set(group['delta'])=={'front','wrist'},'missing difference data')
    for view,summary in group['delta'].items():
        require(type(summary) is dict and set(summary)=={'changed','max_abs','sum_abs'} and
                all(type(v) is int for v in summary.values()), 'pixel fields')
        n,d,s = (summary[k] for k in ('changed','max_abs','sum_abs'))
        require(0<=n<=65536 and 0<=d<=255 and (n==0)==(d==0)==(a['channels'][view]==b['channels'][view])
                and max(0,n+d-1)<=s<=n*3*d, 'invalid image difference')


def validate(job,row):
    ref = anchors()[job['label']][1]
    require(type(row) is dict and set(row)=={'key','reset','command','states','warm','calls','wall_ns','sim_ns'} and
            row['key']==job['key'] and row['reset']==pin(ref['reset']) and row['command']==plan()['command'] and
            type(row['states']) is list and len(row['states'])==280 and all(map(valid,row['states']))
            and len(set(row['states'])|{ref['reset']['end']})==281 and
            type(row['calls']) is list and len(row['calls'])==28 and type(row['sim_ns']) is int and
            row['sim_ns']==14_000_000_000 and type(row['wall_ns']) is int and row['wall_ns']>0, 'invalid run')
    require(type(row['warm']) is dict and 'tick' in row['warm'] and row['warm']['tick'] is None,'unmetered control read')
    checked_pair(row['warm'],job,2,ref['reset']['end'])
    for i,call in enumerate(row['calls']):
        require(type(call) is dict and type(call.get('tick')) is int and call['tick']==10*i,'wrong tick')
        checked_pair(call,job,job['reads'],row['states'][10*i-1] if i else ref['reset']['end'])
    require(sum(s['camera_ns'] for c in row['calls'] for s in c['samples'])<=row['wall_ns'],'camera outside wall')


def count(pairs):
    stats = Counter()
    issues = []
    for context,a,b in pairs:
        stats['compared']+=1
        delta = pc.changed(a['packet'],b['packet'],a['channels'],b['channels'])
        require(delta is not None,'missing component evidence')
        if delta:
            stats.update(delta)
            issues.append(dict(context=context,channels=delta))
    return dict(compared=stats['compared'],different=len(issues),channels={k:stats[k] for k in pc.FIELDS},issues=issues)


def appraise(rows):
    result = {}
    for left,right in [('S1','S2'),('D1','D2'),('S1','D1'),('S2','D2')]:
        result[left+'_'+right] = count((t+':'+str(10*i),rows[t+left]['calls'][i]['samples'][0],
                                       rows[t+right]['calls'][i]['samples'][0]) for t in LABELS for i in range(28))
    doubles = [(key+':'+str(g['tick']),g) for key,r in rows.items() if key[-2]=='D' for g in r['calls']]
    warm = [(key,r['warm']) for key,r in rows.items()]
    for name,cohort in [('same_tick',doubles),('warmup',warm)]:
        summary = count((tag,*g['samples']) for tag,g in cohort)
        summary['pixels'] = {k:dict(changed=sum(g['delta'][k]['changed'] for _,g in cohort),
                                    max_abs=max(g['delta'][k]['max_abs'] for _,g in cohort),
                                    sum_abs=sum(g['delta'][k]['sum_abs'] for _,g in cohort)) for k in ('front','wrist')}
        result[name] = summary
    result['warm_to_tick0'] = count((k,r['warm']['samples'][1],r['calls'][0]['samples'][0]) for k,r in rows.items())
    history = Counter()
    for key,row in rows.items():
        ref = anchors()[key[:4]][1]
        shot = row['calls'][0]['samples'][0]
        history['packet']+=int(shot['packet']!=ref['packet'])
        for channel,cam in zip(('front','wrist'),('agentview','robot0_eye_in_hand'),strict=True):
            history[channel]+=int(shot['channels'][channel]!=ref['captures'][0][cam]['rgb'])
    elapsed = {}
    for profile in 'SD':
        block = [row for key,row in rows.items() if key[-2]==profile]
        shots = [q for row in block for g in row['calls'] for q in g['samples']]
        elapsed[profile] = dict(runs=len(block),wall_ns=sum(r['wall_ns'] for r in block),
                                sim_ns=sum(r['sim_ns'] for r in block),camera_ns=sum(q['camera_ns'] for q in shots),
                                camera_pairs=len(shots),actor_wait_ns=0)
    return dict(contrasts=result,clocks=elapsed,first_vs_history=dict(total=len(rows),differences=dict(history)))


def verify(doc,seal):
    spec = plan()
    require(valid(seal) and pin(doc)==seal and type(doc) is dict and set(doc)=={'plan','trials'} and
            doc['plan']==pin(spec) and type(doc['trials']) is list and len(doc['trials'])==16,'incomplete series')
    rows = {}
    traces = {}
    for j,row in zip(spec['jobs'],doc['trials'],strict=True):
        validate(j,row)
        require(traces.setdefault(j['label'],row['states'])==row['states'], 'different physical history')
        rows[j['id']] = row
    return dict(schema=VERSION,plan=pin(spec),seal=seal,starts=len(traces),processes=len(rows),
                ticks=280*len(rows),actor_calls=0,score=None,**appraise(rows))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--verify',type=Path)
    args = cli.parse_args()
    summary = verify(load(args.archive),args.seal)
    if args.verify:
        require(encode(read(args.verify))==encode(summary),'changed report')
    print(encode(summary).decode('ascii'))
