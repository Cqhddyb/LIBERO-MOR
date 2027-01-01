"""Post hoc description only: which terminal predicates co-fail after a single measured wait?"""
import argparse
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit426 as audit
import suffix426 as split
from run426 import d,check,summarize,HERE,canonical,digest,need,read,save

REPORT = 'dfbcd575a9575463e4285513001eb9e79b3bf9920b6c37aa94ebc20fa0cc906d'


def terminal(z,gap,side):
    """In physical order, without permuting the contact, support or nominal bits."""
    need(len(z)==280 and side in (0,1) and 70000<=abs(gap)<=120000,'wrong reference')
    tail = z[-20:]
    errors = [abs(gap+r[8]-r[4*side]) for r in tail]
    direction = -1 if gap>0 else 1
    net = direction*sum(row[8]-(z[k-1][8] if k else 0) for k,row in enumerate(z) if row[12]&4)
    tests = dict(depth=max(errors)<=20000,along=all(abs(gap+r[8])<=20000 for r in tail),
                 lateral=all(abs(r[9])<=20000 for r in tail),support=all(r[14]==7 for r in tail),
                 withdrawn=all(r[12]==0 for r in tail),contact_progress=net>=1000,
                 no_protected=not any(r[12]&3 for r in z),
                 safe=all(abs(r[10])<=5000 and max(r[3::4][:3])<=10000 and
                          all(sum(x*x for x in r[i:i+3])<=10000**2 for i in (0,4)) for r in z))
    ok = all(tests.values())
    simple = all(r[15] & (1<<side) for r in tail)
    independent = audit.grade(z,gap,side)
    need(ok==independent['strict'] and simple==independent['nominal'],'other audit differs')
    return dict(tests=tests,nominal=simple,strict=ok,final_gap_um=errors[-1],peak_tail_gap_um=max(errors),
                contact_ticks=sum(bool(r[12]) for r in tail))


def measure(ref,z):
    side = ref['job']['side']
    gap = ref['start']['screen']['start']['gaps_um'][side]
    v = terminal(z,gap,side)
    a,_ = d.h.pairs.judge(ref['start'],side,z)
    flags = v['tests']
    release = all(flags[k] for k in ('depth','along','lateral','support','withdrawn'))
    need(a['strict']==v['strict'] and a['nominal20']==v['nominal'] and a['relation20']==flags['depth'] and
         release==a['released20'] and (a['contact_progress_um']>=1000)==flags['contact_progress'] and
         a['safe']==flags['safe'] and (a['other_ticks']==0)==flags['no_protected'] and
         v['final_gap_um']==abs(a['final_gap_um']),'disagrees with native criteria')
    return dict(pair=ref['job']['pair'],side=side,**v)


def count(rows):
    if not rows:
        return None
    failures = Counter('+'.join(k for k,v in r['tests'].items() if not v) or 'pass' for r in rows)
    return dict(n=len(rows),strict=sum(r['strict'] for r in rows),nominal=sum(r['nominal'] for r in rows),
                passes={k:sum(r['tests'][k] for r in rows) for k in rows[0]['tests']},
                final_gap_um=[f(r['final_gap_um'] for r in rows) for f in (min,max)],
                peak_tail_gap_um=[f(r['peak_tail_gap_um'] for r in rows) for f in (min,max)],
                contact_ticks=[f(r['contact_ticks'] for r in rows) for f in (min,max)],patterns=dict(failures))


def describe(archive):
    refs = d.sources(archive)
    plan = d.opened(refs)
    cells,complete = defaultdict(list),[]
    for ref in refs.values():
        cells[ref['condition']+'_original'].append(measure(ref,ref['record']['signals']))
    for phase in d.clocks.PHASES:
        complete.extend(check(plan,phase,refs)['rows'])
        units = json.loads(gzip.decompress((HERE/(phase+'.json.gz')).read_bytes()))['units']
        if phase=='rest':
            split.verify_split(plan,units)
        for j,u in zip(plan['phases'][phase],units,strict=True):
            ref = refs[j['source']]
            need(ref['condition']==j['condition'] and ref['job']['side']==j['side'],'different group')
            cells[j['condition']+'_'+j['wait']].append(measure(ref,u['motion']['signals']))
    need(digest(summarize(complete))==digest(read(HERE/'card.json'))==REPORT,'not the sealed measurement')
    need(len(cells)==6 and all(len(rows)==len({(r['pair'],r['side']) for r in rows})==16 for rows in cells.values())
         and len({frozenset((r['pair'],r['side']) for r in rows) for rows in cells.values()})==1,'broken matching')
    return dict(report=REPORT,post_hoc=True,new_executions=0,cells={k:dict(all=count(rows),
                nominal_only=count([r for r in rows if r['nominal'] and not r['strict']]),rows=rows)
                for k,rows in sorted(cells.items())})


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--out',type=Path)
    args = cli.parse_args()
    with d.clocks.rua.archive402(args.pairs_zip) as archive:
        card = describe(archive)
    if args.out:
        save(args.out,card)
    for label,data in card['cells'].items():
        print(label,canonical(data['all']),canonical(data['nominal_only']))
    print('Post hoc description SHA-256:',digest(card))
