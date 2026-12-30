"""Cross-check paired costs and two source-image identities without importing the renderer or the scorer."""
from collections import Counter,defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
NAMES = ['per_read','shared_pixels','shared_renderer','both']


def checksum(doc):
    return sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def check(ok,label):
    if not ok:
        raise ValueError(label)


def read(rows,summary,dev):
    check(len(dev)==len(rows)==16 and checksum(dev)=='d728b2378479ef7dcf6d36542785cbdbcc18d1e0d8d953f0908cdc74ed0b94df'
          and checksum(rows)==summary['ledger'],'inputs')
    values = defaultdict(dict)
    positions = Counter()
    pairs = Counter()
    counters = defaultdict(Counter)
    for i,seq in enumerate(rows):
        check([r['mode'] for r in seq]==[(i+x)%4 for x in (0,1,3,2)],'unexpected sequence')
        for k,r in enumerate(seq):
            mode = r['mode']
            positions[mode,k] += 1
            if k:
                pairs[seq[k-1]['mode'],mode] += 1
            source = dev[i]
            v = r['replay']
            check(r['position']==source['index']==i and v['ticks']==840 and v['physical']==source['physical'] and
                  v['images']==[d['packet'] for d in source['receipt']['decisions']],'not a matched replay')
            check([q['tick'] for q in r['calls']]==[280,560],'wrong camera boundaries')
            for c in r['calls']:
                check(c['hit'] is (mode in (1,3)) and c['produced']+int(c['hit'])==2 and c['ns']>0,'reads')
                counters[mode].update(renders=c['produced'],contexts=c['created'],hits=int(c['hit']))
            cost = sum(c['ns'] for c in r['calls'])+r['close_ns']
            check(r['wall_ns']>=cost>r['close_ns']>0,'time')
            values[mode][i] = (cost,r['wall_ns'])
    check(len(positions)==16 and len(pairs)==12 and set(positions.values())==set(pairs.values())=={4},'balance')
    lines = []
    for k,name in enumerate(NAMES):
        info = summary['modes'][name]
        check([info[f] for f in ('renders','contexts','hits')]==[[64,64,0],[32,32,32],[64,16,0],[32,16,32]][k]
              and all(info[f]==v for f,v in counters[k].items()), 'camera accounting')
        for j,clock in enumerate(('camera','wall')):
            xs = [values[k][i][j] for i in range(16)]
            check(info[clock]==dict(median_ns=median(xs),total_ns=sum(xs)),'aggregate')
            if not k:
                continue
            for left in ([0] if k!=3 else [0,1,2]):
                before = [values[left][i][j] for i in range(16)]
                paired = list(zip(before,xs))
                result = summary['paired'][NAMES[left]+'_to_'+name][clock]
                expected = dict(faster=sum(a>b for a,b in paired),slower=sum(a<b for a,b in paired),
                                tied=sum(a==b for a,b in paired),saved_ns=sum(before)-sum(xs),
                                median_saving_ns=median(a-b for a,b in paired),ratio_of_totals=sum(xs)/sum(before),
                                median_paired_ratio=median(b/a for a,b in paired))
                check(result==expected,'paired result')
        lines.append((name,*(round(info[v]['median_ns']/1e9,4) for v in ('camera','wall'))))
    check(summary['ticks']==16*4*840 and summary['score'] is None and
          summary['model_calls']==summary['new_scored_episodes']==0,'scope')
    return lines


if __name__=='__main__':
    data,summary = [json.loads((HERE/(k+'.json')).read_bytes()) for k in ('measurements','card')]
    source = json.loads(gzip.decompress((HERE.parent/'codex-300-rua-live-split/dev.json.gz').read_bytes()))
    check(checksum(summary)=='2bfc171d8959059c57b0a24a6f2696caacc4600849582e0b913b15f826e86e18', 'unsealed card')
    for line in read(data,summary,source):
        print(*line)
    print(checksum(summary))
