"""Independent audit using sets of ticks; --original also validates the original source chain."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import read491 as r
from read491 import digest, require


BAD = dict(invalid='0124567',predicate_missing='0246',receiver_contact_missing='0145',finger_contact='4567')


def count(series,invalid):
    bad = [{t for t in range(281,561) if col[t-1] in invalid} for col in series]
    def blocks(ticks):
        return {(i+9)//10*10 for i in ticks}
    groups = []
    for ticks in bad:
        starts,stops = (sorted(ticks-{t+delta for t in ticks}) for delta in (1,-1))
        groups.append([set(range(a,b+1)) for a,b in zip(starts,stops,strict=True)])
    unseen = [blocks(times)-times for times in bad]
    double = [b-{t+10 for t in times} for b,times in zip(unseen,bad)]
    d = dict(ticks=sum(map(len,bad)),runs=sum(map(len,groups)),affected_blocks=sum(len(blocks(b)) for b in bad),
             end_positive=sum(len(blocks(b)&b) for b in bad),hidden=sum(map(len,unseen)),
             both_ends_clear=sum(map(len,double)),terminal_hidden=sum(560 in b for b in unseen),
             paths_with_hidden=sum(map(bool,unseen)),paths_with_clear_ends=sum(map(bool,double)),
             affected_paths=sum(map(bool,bad)),sampled={})
    for stride in [1,2,5,10]:
        samples = set(range(280+stride,561,stride))
        lag = [min(b&samples)-min(b) for b in bad if b&samples]
        delays = [min(g&samples)-min(g) for gs in groups for g in gs if g&samples]
        d['sampled'][str(stride)] = dict(seen_runs=len(delays),missed_runs=d['runs']-len(delays),
            paths_with_missed_runs=sum(any(g.isdisjoint(samples) for g in gs) for gs in groups),
            paths_never_seen=d['affected_paths']-len(lag),delay_in_seen_runs=dict(Counter(map(str,delays))),
            first_seen_lag_by_path=dict(Counter(map(str,lag))))
    return d


def verify(original=False):
    data = r.report()
    plans,rows,old = r.inputs()
    if original:
        sys.path[:0] = [str(r.S/'codex-196-rua-passive-retention-control'),
                        str(r.S/'codex-195-rua-retention-interface')]
        import card196,export195
        require(digest(card196.check())==r.HOLD,'old matched controls')
        layout,items,ref = export195.transfer()
        require(digest(ref)==r.LEARNED and layout==plans['active'] and items==rows['active'],'original export mismatch')
    for side in plans:
        bank = {row['arm']:row for row in rows[side]}
        cols = {o:[bank[c[o]]['events'][c['targets'][i]] for c in plans[side]['cases']]
                for i,o in enumerate(('sentence','reverse'))}
        cols['all'] = cols['sentence']+cols['reverse']
        for order,traces in cols.items():
            record = data[side]['by_order'][order]
            require(all(x[270:280]=='3'*10 for x in traces) and record['paths']==record['eligible']==len(traces)
                    and record['blocks']==28*len(traces),'missed trajectory')
            for key,invalid in BAD.items():
                require(count(traces,invalid)==record[key],'independent-count mismatch: '+key)
    return data


if __name__=='__main__':
    require(sys.argv[1:] in ([],['--original']),'unknown option')
    print(digest(verify(bool(sys.argv[1:]))))
