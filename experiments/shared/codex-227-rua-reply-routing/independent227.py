"""Independent recount from original physical ledgers. No simulator or benchmark imports."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAMES = dict(living='codex-131-rua-living-hybrid',tray='codex-176-rua-tray-hybrid')
PHASES = [('pick',0),('place',140),('release',240),('report',280)]


def require(ok):
    if not ok:
        raise ValueError('routing evidence mismatch')


def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def words(item):
    return [q['reply']['choice'] for q in item['queries']]


def eligible(name,left,right):
    a,b = left['row'],right['row']
    p,q = a['physical'],b['physical']
    require(a['fault'] is False and b['fault'] is True and all(a[k]==b[k] for k in ('init','goal','switch')))
    same = p['prefixes']['220']==q['prefixes']['220'] and all(
        a['online']['decisions'][n]['reply']['query']==b['online']['decisions'][n]['reply']['query']
        for n in (0,1))
    target = [dict(a='PUDDING',b='CHEESE')[a['goal'][0]],
              dict(p='PLATE',r='TRAY' if name=='tray' else 'BASKET')[a['goal'][1]]]
    clean = not p['held'] and (name=='living' or (not p['changed'] and p['target_mask']==0))
    routed = words(right)[:2]==target and (name=='living' or words(left)[:2]==target)
    return same and clean and routed and q['changed']==list(range(221,241)) and q['target_mask']==3


def recount(split):
    plan = json.loads((HERE/'plan.json').read_bytes())
    doc = json.loads((HERE/(split+'.json')).read_bytes())
    require(digest(plan)==doc['roster']=='c04b4e70dae555d06d761986f9ff4417a617a30f7bbaa1ebd46b5086c93f9156')
    judge = HERE.parent/'codex-225-rua-judge-target'/(split+'.json')
    require(doc['split']==split and doc['source_audit']==digest(json.loads(judge.read_bytes())))
    require(doc['new_episodes']==doc['new_model_calls']==0 and set(doc['panels'])==set(NAMES))
    for name,folder in NAMES.items():
        raw = gzip.decompress((HERE.parent/folder/'episodes.json.gz').read_bytes())
        require(hashlib.sha256(raw).hexdigest()==plan['sources'][name])
        items = [r for r in json.loads(raw)['records'] if (r['row']['init']==0)==(split=='development')]
        summary = doc['panels'][name]
        meta = plan['panels'][name]
        jobs = meta['splits'][split]['trials']
        n = len(items)
        require(n==summary['episodes']==2*summary['pairs']==len(jobs) and 4*n==summary['recorded_calls'])
        require([r['row']['key'] for r in items]==[j['id'] for j in jobs] and len({j['id'] for j in jobs})==n)
        for item,j in zip(items,jobs,strict=True):
            row = item['row']
            require(digest(row['physical'])==row['replay'] and row['goal']==j['final'] and
                    row['init']==j['layout'] and row['fault']==j['interrupted'])
        valid = [i for i in range(0,n,2) if eligible(name,items[i],items[i+1])]
        release = [words(item)[2] for item in items]
        normal = sum(release[i:i+2]==['RETRACT','RETRY'] for i in valid)
        reversed_ok = sum(release[i:i+2]==['RETRY','RETRACT'] for i in valid)
        require(summary['release']==dict(eligible=len(valid),appropriate=normal,reversed_appropriate=reversed_ok))
        receipts = []
        changed = [0]*4
        equal = [0]*4
        for i in range(0,n,2):
            for k,(stage,tick) in enumerate(PHASES):
                expected = []
                for idx in (i,i+1):
                    item,job = items[idx],jobs[idx]
                    call = item['queries'][k]
                    obs = item['row']['online']['decisions'][k]
                    menu = meta['menu'][k]
                    packet = digest([item['trace']['manifest_sha256'],stage,tick,call['prompt'],call['reply']['query'],
                                     obs['rgb'],obs['opening'],menu])
                    require(not obs['reused'] and packet==job['packets'][k])
                    q = dict(slot=str(idx%2),episode=job['id'],stage=stage,tick=tick,packet=packet,menu=menu,deadline_ns=None)
                    w = words(item)[k]
                    require(w in menu or w=='INVALID')
                    expected.append(dict(question=q,answer=w if w in menu else None,status='accepted' if w in menu else 'invalid'))
                receipts.append([digest(expected)]*2)
                equal[k]+=jobs[i]['packets'][k]==jobs[i+1]['packets'][k]
                changed[k]+=words(items[i])[k]!=words(items[i+1])[k]
        require(digest(receipts)==summary['callback_evidence'])
        for k,(stage,_) in enumerate(PHASES):
            require(summary['checks'][stage]==dict(pairs=n//2,changed_pairs=changed[k],identical_packets=equal[k],
                    in_order_verified=n,reversed_verified=n,wrong_slot_if_positional=n))
        positives = {i for i,item in enumerate(items) if item['row']['physical']['process']['terminal']['strict']}
        for key,toggle in [('bound',0),('positional_reversed',1)]:
            done = {i for i in range(n) if words(items[i^toggle])[3]=='DONE'}
            failed = {i for i in range(n) if words(items[i^toggle])[3]=='FAILED'}
            require(summary['report'][key]==dict(n=n,strict=len(positives),done=len(done),false_done=len(done-positives),
                    missed=len(positives&failed),invalid=n-len(done|failed)))
        print(name,n,'calls',4*n,'same',equal,'changed',changed,'eligible',len(valid),'appropriate',normal,reversed_ok)
    print(digest(doc))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('split',choices=('development','transfer'))
    recount(parser.parse_args().split)
