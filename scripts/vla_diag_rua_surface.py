"""Group verified 400 reference choices by surface and ordered object pair. No self-reported OOD."""
import argparse
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_pair_host as h
from vla_diag_pair_host import canonical, digest, need, read, save

VERSION = 'reference-surface-transfer-v1'


def verified(cat, plan, pin, evidence, seal):
    """Read only a complete native panel. Don't impute exposure or internal action choice."""
    native = h.verify(cat,plan,pin,evidence,seal)
    lookup = {s['id']:s for s in h.pairs.select(cat,plan['ids'])}
    need(all(s['code']=='400' for s in lookup.values()),'only complete reference-choice groups are eligible')
    rows, switches = [], 0
    for r,tr in zip(native['report']['rows'],evidence['traces'],strict=True):
        s = lookup[r['pair']]
        mover,ref = s['meanings'][r['side']]
        a = r['assigned']
        switches += sum(left['writer']=='skill' and right['writer']=='direct'
                        for left,right in zip(tr['blocks'],tr['blocks'][1:]))
        rows.append(dict(pair=r['pair'],side=r['side'],surface=s['room'],mover=mover,reference=ref,
                         exposure='unknown',right_head=None,strict=a['strict'],low_impact=a['low_impact'],
                         nominal=a['nominal20'],opposite=r['swapped_read_only']['strict'],
                         touched=a['first_target'] is not None,protected=a['first_other'] is not None,
                         released20=a['released20'],ever_lost=a['ever_lost'],lost_at_end=a['lost_at_end'],
                         final_gap_um=a['final_gap_um']))
    t = native['transport']
    return dict(pin=pin,seal=seal,native=digest(native),rows=rows,actor=digest(plan['actor']),
                transport=dict(t,switch_to_direct=switches,wall_minus_sim_ns=t['wall_ns']-t['sim_ns']))


def counts(rows):
    starts = {r['pair'] for r in rows}
    idx = {(r['pair'],r['side']):r for r in rows}
    need(starts and len(rows)==len(idx)==2*len(starts) and
         set(idx)=={(s,j) for s in starts for j in (0,1)}, 'missing or repeated instruction')
    for s in starts:
        a,b = idx[s,0],idx[s,1]
        need(a['surface']==b['surface'] and a['mover']==b['mover'] and a['reference']!=b['reference'],
             'not a matched choice')
    totals = {k:sum(r[k] for r in rows) for k in ('strict','low_impact','nominal','opposite','touched',
              'protected','released20','ever_lost','lost_at_end')}
    both = sum(idx[s,0]['strict'] and idx[s,1]['strict'] for s in starts)
    head = None
    if any(r['right_head'] is not None for r in rows):
        need(all(type(r['right_head']) is bool for r in rows),'partial action-head evidence')
        correct = [r for r in rows if r['right_head']]
        head = dict(right=len(correct), wrong=len(rows)-len(correct),
                    wrong_but_strict=sum(not r['right_head'] and r['strict'] for r in rows),
                    right_no_touch=sum(not r['touched'] for r in correct),
                    right_touch_failed=sum(r['touched'] and not r['strict'] for r in correct),
                    right_strict=sum(r['strict'] for r in correct))
        need(head['right_no_touch']+head['right_touch_failed']+head['right_strict']==head['right'],
             'inconsistent touch and success')
    return dict(requests=len(rows),starts=len(starts),both=both,head=head,**totals)


def summarize(rows):
    overall = counts(rows)
    surfaces = sorted({r['surface'] for r in rows})
    pairs = sorted({(r['mover'],r['reference']) for r in rows})
    coverage = []
    for m,q in pairs:
        group = [r for r in rows if (r['mover'],r['reference'])==(m,q)]
        hit = {s:[sum(r['strict'] for r in group if r['surface']==s),sum(r['surface']==s for r in group)]
               for s in surfaces}
        exposure, = {r['exposure'] for r in group}
        coverage.append(dict(mover=m,reference=q,exposure=exposure,by_surface=hit,
                             any=any(n for n,d in hit.values()),complete=all(d>0 for n,d in hit.values()),
                             every=all(n>0 for n,d in hit.values()) if len(surfaces)>1 and
                                   all(d>0 for n,d in hit.values()) else None))
    eligible = [x for x in coverage if x['every'] is not None]
    def split(group):
        return {k:counts([r for r in group if r['exposure']==k]) for k in sorted({r['exposure'] for r in group})}
    return dict(overall=overall,by_exposure=split(rows),surfaces=surfaces,
                by_surface={s:split([r for r in rows if r['surface']==s]) for s in surfaces},
                meanings=coverage,any_success=[sum(x['any'] for x in coverage),len(coverage)],
                every_surface=[sum(x['every'] for x in eligible),len(eligible)] if eligible else None)


def combine(parts):
    actor, = {p['actor'] for p in parts}
    rows = sorted((r for p in parts for r in p['rows']),key=lambda r:(r['pair'],r['side']))
    totals = Counter()
    for p in parts:
        totals.update(p['transport'])
    need(totals['episodes']==totals['replays']==len(rows), 'incomplete replays')
    return dict(protocol=VERSION,actor=actor,clock='lockstep',certified=False,rows=rows,
                sources=[{k:p[k] for k in ('pin','seal','native')} for p in parts],
                transport=dict(totals),card=summarize(rows))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--plan',type=Path,required=True)
    cli.add_argument('--pin',required=True)
    cli.add_argument('--evidence',type=Path,required=True)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--out',type=Path)
    args = cli.parse_args()
    import vla_diag_rua as rua
    part = verified(rua.catalog('pairs',args.pairs_zip),read(args.plan),args.pin,read(args.evidence),args.seal)
    result = combine([part])
    if args.out:
        save(args.out,result)
    print(canonical(dict(report=digest(result),card=result['card'])))
