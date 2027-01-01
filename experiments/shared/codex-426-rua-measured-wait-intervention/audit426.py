"""Recount the 400 reference verdict directly in physical object order, without a simulator."""
import argparse
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run426 as runner
from run426 import d,HERE,canonical,digest,need,read,save


def grade(rows,gap,ref):
    # Two stationary references in columns 0 and 4; commanded mover in column 8.
    need(len(rows)==280 and ref in (0,1),'wrong signal count')
    terminal = all(r[12]==0 and r[14]==7 and abs(gap+r[8]-r[4*ref])<=20000 and
                   abs(gap+r[8])<=20000 and abs(r[9])<=20000 for r in rows[-20:])
    progress = sum(r[8]-prior for r,prior in zip(rows,[0]+[q[8] for q in rows[:-1]]) if r[12]&4)
    safe = all(abs(r[10])<=5000 and max(r[3],r[7],r[11])<=10000 and
               sum(z*z for z in r[:3])<=10000**2 and sum(z*z for z in r[4:7])<=10000**2 for r in rows)
    touches = sum(bool(r[12]&3) for r in rows)
    sufficient = terminal and safe and (progress if gap<0 else -progress)>=1000
    return dict(strict=sufficient and touches==0,low_impact=sufficient and touches<=2,
                nominal=all(r[15] & (1<<ref) for r in rows[-20:]),protected=touches>0)


def verify(archive,phases):
    refs = d.sources(archive)
    plan = d.opened(refs)
    parts = [runner.check(plan,k,refs) for k in phases]
    report = runner.summarize([r for part in parts for r in part['rows']])
    claims = {r['key']:r for r in report['rows']}
    groups = defaultdict(list)
    for k in phases:
        evidence = json.loads(gzip.decompress((HERE/(k+'.json.gz')).read_bytes()))
        for job,u in zip(plan['phases'][k],evidence['units'],strict=True):
            ref = refs[job['source']]
            z = u['motion']['signals']
            t = ref['trace']['blocks'][8]
            condition,arm = job['condition'],job['wait']
            ns = ref['waits']['exchange'] if arm=='exchange' else t['skill_ns']+t['upper_ns']
            blocked = sum(tick*50_000_000<ns for tick in range(120))
            row = claims[job['key']]
            side = ref['job']['side']
            gaps = ref['start']['screen']['start']['gaps_um']
            a = grade(z,gaps[side],side)
            before = grade(ref['record']['signals'],gaps[side],side)['strict']
            need(grade(z,gaps[1-side],1-side)['strict']==row['opposite'] and
                 all(row[name]==value for name,value in a.items()) and row['before']==before and
                 job['ticks']==blocked==row['blocked'] and row['after']==120-blocked and job['ns']==ns and
                 ref['record']['signals'][:160]==z[:160] and row['in_contact_at_fork']==bool(z[159][12]&4),
                 'independent clock, baseline, prefix or outcome difference')
            groups[condition+'_'+arm].append((job['pair'],side,blocked,before,a['strict']))
    for label,items in groups.items():
        cell = report['cells'][label]
        pairs = Counter(pair for pair,_,_,_,ok in items if ok)
        freq = Counter((before,ok) for _,_,_,before,ok in items)
        need(cell['n']==len(items) and cell['strict']==freq[True,True]+freq[False,True] and
             cell['lost']==freq[True,False] and cell['retained']==freq[True,True] and cell['gained']==freq[False,True]
             and cell['no_followup']==sum(t==120 for _,_,t,_,_ in items) and
             cell['both']==[sum(v==2 for v in pairs.values()),len(items)//2],'independent aggregate difference')
    return report


def text(report):
    lines = ['One injected wait. Frozen suffix, 20 Hz. Not live Pace or another model run.',
             'condition | lockstep strict | delayed strict | retained | lost | gained | zero suffix | both']
    for name,cell in report['cells'].items():
        n = cell['n']
        lines.append(f"{name} | {cell['before']}/{n} | {cell['strict']}/{n} | {cell['retained']} | "
                     f"{cell['lost']} | {cell['gained']} | {cell['no_followup']} | {cell['both'][0]}/{cell['both'][1]}")
    return '\n'.join(lines+['Report SHA-256: '+digest(report)])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--pilot',action='store_true')
    cli.add_argument('--out',type=Path)
    args = cli.parse_args()
    with d.clocks.rua.archive402(args.pairs_zip) as path:
        card = verify(path,('pilot',) if args.pilot else ('pilot','rest'))
    if args.out:
        save(args.out,card)
    print(text(card))
