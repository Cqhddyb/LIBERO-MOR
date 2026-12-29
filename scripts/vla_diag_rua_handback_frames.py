"""Atlas: read-only checks on paired RGB samples during a fixed split delegation."""
from hashlib import sha256
import json
import re

TICKS = (220,280)
PREFIXES = '72ca11bef0ffc9998d4d346dd50faf641a5c42375341c0004532bd38ef83c224'
SCHEMA = 'two-bin-exchanged-split-frames-v1'


def need(ok,message):
    if not ok:
        raise ValueError(message)


def pin(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def digest(s):
    return type(s) is str and bool(re.fullmatch('[0-9a-f]{64}',s)) and int(s,16)>0


def orders(prefixes):
    need(pin(prefixes)==PREFIXES and len(prefixes)==600,'unlocked command roster')
    return [dict(source=r,token=pin([SCHEMA,r,TICKS])) for r in prefixes if r['index']%4 in (1,2)]


def sample_key(ticket,tick):
    need(type(tick) is int and tick in TICKS,'unexpected sample tick')
    return pin([ticket['token'],tick])


def verify(ticket,row,states):
    need(set(row)=={'ticket','replay','states','views','engine'} and pin(ticket)==pin(row['ticket']) and
         row['engine']=='mesa-llvmpipe' and row['replay']==ticket['source']['receipt'] and
         row['states']==states and digest(states),'unmatched action replay')
    for tick,v in zip(TICKS,row['views'],strict=True):
        need(set(v)=={'tick','capture','before','after_first','after_second','rgb','repeat'} and v['tick']==tick
             and type(v['tick']) is int and sample_key(ticket,tick)==v['capture'],'wrong sample ticket')
        need(digest(v['before']) and v['before']==v['after_first']==v['after_second'],'observation advanced physics')
        need(type(v['rgb']) is list and len(v['rgb'])==2 and all(map(digest,v['rgb'])) and
             v['rgb'][0]!=v['rgb'][1] and v['repeat']==v['rgb'],'unverified repeated images')
    return True


def report(tickets,rows,states):
    need(rows and len(rows)%2==0,'missing matched placement')
    for t,r,s in zip(tickets,rows,states,strict=True):
        verify(t,r,s)
    flat = [v for r in rows for v in r['views']]
    need(len({v['capture'] for v in flat})==2*len(rows),'repeated capture ID')
    out = {}
    for j,tick in enumerate(TICKS):
        pairs = [(a['views'][j]['rgb'],b['views'][j]['rgb']) for a,b in zip(rows[::2],rows[1::2],strict=True)]
        out[str(tick)] = dict(pairs=len(pairs),different_front=sum(a[0]!=b[0] for a,b in pairs),
                              different_wrist=sum(a[1]!=b[1] for a,b in pairs),
                              different_pair=sum(a!=b for a,b in pairs))
    return dict(tapes=len(rows),ticks=560*len(rows),captures=len(flat),distinct_rgb=len({tuple(v['rgb']) for v in flat}),
                receipts=pin(rows),by_tick=out)
