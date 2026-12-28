"""Independently verify every fixture outcome from the original 135 action tree; standard library."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TREE = ROOT.parent / 'codex-135-rua-physical-action-tree'
PIN = {'pilot':'b6d04767d770bf559d06a195a41eba545f650a9c9d981acf4619337d44d54d16',
       'transfer':'0878a5a1abd3a46a6fde40392e5104c42a327fa1588bf619f755bd9276450c4c'}


def check(ok):
    if not ok:
        raise ValueError('invalid physical or concurrent evidence')


def digest(x):
    return sha256(json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()


def audit(part, data=None):
    plan = json.loads((ROOT/(part+'-plan.json')).read_bytes())
    check(digest(plan) == PIN[part])
    if data is None:
        data = json.loads((ROOT/'pilot.json').read_bytes() if part=='pilot' else
                          gzip.decompress((ROOT/'transfer.json.gz').read_bytes()))
    raw = (TREE/'freeze.json').read_bytes().replace(b'\r\n',b'\n')
    check(sha256(raw).hexdigest()=='83161793f20e773835283e1065d275747ee8ff35403e35c8dbd5980dace913be')
    jobs = json.loads(raw)['jobs']
    raw = gzip.decompress((TREE/'leaves.json.gz').read_bytes())
    check(sha256(raw).hexdigest()=='7f4ecbf9d6d5e36b840647549bc64da3e8b1a2b2cd4809a1a68311d0860831d1')
    leaves = json.loads(raw)
    indices = list(range(2) if part=='pilot' else range(2,10))
    check(data['plan']==PIN[part] and [w['index'] for w in data['waves']]==indices)
    totals = dict(episodes=0, ticks=0, returns=0, direct_ticks=0, reads=0, captures=0,
                  wrong_slot=0, stale=0, spent=0, reverse_batches=0, different_decisions=0)
    prior, last = {}, -1
    for batch, roster in zip(data['waves'], plan['waves'], strict=True):
        index = batch['index']
        for k,item in enumerate(roster['slots']):
            i = index*8+k*2
            a, b = jobs[i:i+2]
            check(item['branch']==i and item['route']==a['route']==b['route'] and
                  a['fault']==b['fault']==item['blocked'] and a['init']==b['init']==item['layout'])
            x = batch['serial'][k]['trace']
            check(digest(x)==item['expected']==digest(batch['fleet'][k]['trace']))
            v = leaves[i]['views'][2]
            gap = '%.3f' % v['opening']
            text = ('Original instruction: Complete the supplied placement.\nUser update: No change.\n'
                    'Current gripper opening: '+gap+'\nInspect the gripper now. Choose RETRY or RETRACT.')
            packet = sha256(sha256(text.encode()).digest() + bytes.fromhex(''.join(v['rgb']))).hexdigest()
            j = i + (int(gap.replace('.','')) < 750)
            branch, leaf = jobs[j], leaves[j]
            p = leaf['physical']
            check(branch['key']==p['key'] and x['packet']==packet and x['views']==leaf['views'] and
                  x['decision']==branch['suffix'] and leaf['replay']==digest([p,[r['opening'] for r in x['views']]]))
            check(all(x[m]==p['common'][m] for m in ['requested','commands','states']))
            direct = [260] if j!=i else []
            ends = list(range(20,281,20))
            check(x['returned']==[t for t in ends if t not in direct] and
                  x['writers']==''.join('D' if t in direct else 'S' for t in ends))
            if k%2:
                totals['different_decisions'] += int(x['decision']!=batch['serial'][k-1]['trace']['decision'])
        for mode in (('fleet','serial') if index%2 else ('serial','fleet')):
            parallel = mode=='fleet'
            issued, sent = [], []
            check(len(batch[mode])==4)
            for i,row in enumerate(batch[mode]):
                slot = i if parallel else 0
                ep = digest([plan['schema'], roster['slots'][i]['key'], mode])
                check(row['slot']==slot and row['episode']==ep and
                      row['guard']=={'spent':True,'cross':parallel,'prior':prior.get(slot)})
                totals['stale'] += int(slot in prior)
                prior[slot] = ep
                totals['wrong_slot'] += int(parallel)
                totals['spent'] += 1
                n = row['ns']
                check(last < n['start'] < n['waiting'] < n['submitted'] < n['sent'] < n['resumed'] < n['finish']
                      < n['start'] + 120_000_000_000)
                check(0 < row['camera_ns'] <= n['finish']-n['resumed']+n['waiting']-n['start'])
                if not parallel:
                    last = n['finish']
                issued.append(n['submitted'])
                sent.append(n['sent'])
                totals['episodes'] += 1
                totals['ticks'] += 280
                totals['returns'] += len(row['trace']['returned'])
                totals['direct_ticks'] += 20 * row['trace']['writers'].count('D')
                check(row['sensors']==dict(requests=16,hits=8,captures=8))
                totals['reads'] += row['sensors']['requests']
                totals['captures'] += row['sensors']['captures']
            if parallel:
                check(issued[0]<issued[1]<issued[2]<issued[3]<sent[3]<sent[2]<sent[1]<sent[0])
                last = max(row['ns']['finish'] for row in batch[mode])
                totals['reverse_batches'] += 1
    return dict(digest=digest(data), **totals)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('part',choices=PIN)
    print(json.dumps(audit(ap.parse_args().part),sort_keys=True))
