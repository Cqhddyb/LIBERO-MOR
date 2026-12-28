"""Independent standard-library cross-tab from the two decompressed archives, not normalized rows."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def insist(ok):
    if not ok:
        raise ValueError('archived trial or judge cross-tab mismatch')


def recount(split):
    roster = json.loads((HERE/'plan.json').read_bytes())
    card = json.loads((HERE/(split+'.json')).read_bytes())
    for name,source in [('living','codex-131-rua-living-hybrid'), ('tray','codex-176-rua-tray-hybrid')]:
        raw = gzip.decompress((HERE.parent/source/'episodes.json.gz').read_bytes())
        insist(hashlib.sha256(raw).hexdigest()==roster['sources'][name])
        rows = []
        for item in json.loads(raw)['records']:
            r = item['row']
            if (split=='development')!=(r['init']==0):
                continue
            data = r['physical']
            insist(hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()==r['replay'])
            first = r['goal'] if not r['switch'] else r['goal'][0]+{'p':'r','r':'p'}[r['goal'][1]]
            target = r['goal']
            pick,place,_,answer = [q['reply']['choice'] for q in item['queries']]
            route = (None if 'INVALID' in (pick,place) else {'PUDDING':'a','CHEESE':'b'}[pick]+
                     {'PLATE':'p',('TRAY' if name=='tray' else 'BASKET'):'r'}[place])
            windows = data['endpoint']['window']
            supported = {g for g,track in zip(('ap','ar','bp','br'),windows,strict=True) if track=='3333333333'}
            rows.append((r['key'],first,target,route,supported,data['process']['terminal']['strict'],answer))
        requests = roster['panels'][name][split]['plan']['trials']
        insist([(key,u,v) for key,u,v,*_ in rows]==[(t['id'],t['initial'],t['final']) for t in requests])
        d = card[name]['all']
        insist(len(rows)==d['n'] and sum(r[5] for r in rows)==d['strict'])
        insist(sum(r[6]=='DONE' for r in rows)==d['done'] and sum(r[6]=='FAILED' for r in rows)==d['failed'])
        insist(sum(r[6]=='DONE' and not r[5] for r in rows)==d['false_done']['n'])
        insist(sum(r[6]=='FAILED' and r[5] for r in rows)==d['missed']['n'])
        for j,col in [(1,'initial'),(3,'selected')]:
            grid = [0]*4
            for r in rows:
                if r[j] is not None:
                    grid[2*int(r[2] in r[4])+int(r[j] in r[4])] += 1
            insist(grid==[d[col][k] for k in ('neither','proxy_only','final_only','both')])
            print(name,col,grid)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('split',choices=['development','transfer'])
    recount(ap.parse_args().split)
