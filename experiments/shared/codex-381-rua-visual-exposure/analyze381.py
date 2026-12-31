"""Post-commitment join of RGB-only decisions to existing matched physical controls."""
import argparse
from collections import Counter, defaultdict
import csv
from io import StringIO
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import distances381 as d
from distances381 import HERE, dev, encode, need, pin, px, ref


SPLITS = ('seen','reference_only')
METRICS = ('correct','strict')


def facts(p,doc):
    controls = {(r['index'],r['role'],r['event']):r for g in ref.collect()['groups'] for r in g['pairs']}
    need(len(controls)==48 and len(doc['choices'])==48,'unmatched controls')
    rows = []
    for entry,choice in zip(p['test'],doc['choices'],strict=True):
        i,j,e = (entry[k] for k in ('index','role','event'))
        move,other = ref.task.generate(i,j)[0]['semantic']
        r = controls[i,j,e]
        need(r['images']==entry['images'] and entry['key']==choice['key'] and
             move in dev.ROLE_TARGETS[j] and other in dev.ROLE_TARGETS[1-j],'wrong role or image join')
        keep,redirect = r['strict']
        for v in choice['votes']:
            bank,action = v['bank'],v['redirect']
            supervised = {dev.generate(x['index'],bank)[0]['semantic'][0] for x in p['training'] if x['role']==bank}
            need((move in supervised)==(bank==j) and (other in supervised)==(bank!=j),'coverage error')
            rows.append(dict(index=i,role=j,event=e,condition=r['condition'],target=move,reference=other,
                             bank='AB'[bank],coverage=SPLITS[bank!=j],view=v['view'],neighbors=len(v['nearest']),
                             ties=2*v['positive']==len(v['nearest']),choose_redirect=action,
                             correct=action==(r['condition']=='target'),keep=keep,redirect=redirect,
                             strict=redirect if action else keep,key=entry['key']))
    return sorted(rows,key=lambda r:(r['index'],r['role'],r['event'],r['bank'],r['view']))


def totals(rows):
    n = len(rows)
    need(n>0 and len({r['key'] for r in rows})==n,'duplicate or missing decisions')
    groups = defaultdict(list)
    for r in rows:
        groups[r['index'],r['role']].append(r)
    need(all(sorted(r['condition'] for r in g)==['reference','sham','target'] for g in groups.values()),
         'partial or missing triple')
    def count(f):
        return sum(f(r) for r in rows)
    def triples(k):
        return sum(all(r[k] for r in g) for g in groups.values())
    return dict(n=n,requests=len(groups),correct=count(lambda r:r['correct']),strict=count(lambda r:r['strict']),
                decision_triples=triples('correct'),strict_triples=triples('strict'),ties=count(lambda r:r['ties']),
                changed={c:count(lambda r:r['choose_redirect'] and r['condition']==c)
                         for c in ('target','reference','sham')},
                rescuable=count(lambda r:not r['keep'] and r['redirect']),rescued=count(lambda r:not r['keep'] and r['strict']),
                at_risk=count(lambda r:r['keep'] and not r['redirect']),harmed=count(lambda r:r['keep'] and not r['strict']))


def flow(before,after,field):
    def by_key(rows):
        need(len({r['key'] for r in rows})==len(rows),'duplicate outcome')
        return {r['key']:int(r[field]) for r in rows}
    a,b = by_key(before),by_key(after)
    need(a and a.keys()==b.keys(),'different tasks')
    c = Counter((a[k],b[k]) for k in a)
    return dict(retained=c[1,1],lost=c[1,0],gained=c[0,1],neither=c[0,0],net=c[0,1]-c[1,0])


def analyze(rows):
    need(len(rows)==288,'expected two decisions per view for every physical pair')
    panels,exposure,changes = {},{},{}
    for bank in 'AB':
        old = {}
        panels[bank] = {}
        for v in px.VIEWS:
            rs = [r for r in rows if r['bank']==bank and r['view']==v]
            need(len(rs)==48,'missing bank')
            if v=='before':
                for r in rs:
                    need(old.setdefault((r['index'],r['role']),r['choose_redirect'])==r['choose_redirect'],
                         'negative control saw future')
            panels[bank][v] = dict(all=totals(rs),**{s:totals([r for r in rs if r['coverage']==s]) for s in SPLITS})
            need(panels[bank][v]['seen']['n']==panels[bank][v]['reference_only']['n']==24, 'unbalanced coverage')
    for s in SPLITS:
        sets = {v:[r for r in rows if r['view']==v and r['coverage']==s] for v in px.VIEWS}
        exposure[s] = {v:totals(g) for v,g in sets.items()}
        changes[s] = {x+'_to_'+y:{k:flow(sets[x],sets[y],k) for k in METRICS}
                      for x,y in [('before','current'),('before','difference'),('current','difference')]}
    coverage = {v:{k:flow(*[[r for r in rows if r['view']==v and r['coverage']==s] for s in reversed(SPLITS)],k)
                   for k in METRICS} for v in px.VIEWS}
    interaction = {k:coverage['difference'][k]['net']-coverage['current'][k]['net'] for k in METRICS}
    need(all(interaction[k]==changes['seen']['current_to_difference'][k]['net']-
             changes['reference_only']['current_to_difference'][k]['net'] for k in METRICS),'interaction drift')
    return dict(banks=panels,exposure=exposure,view_change=changes,reference_to_seen=coverage,
                difference_vs_current_by_coverage=interaction,details=pin(rows))


def files(distances):
    p,doc = d.verify()
    need(pin(doc)==distances,'untrusted choices')
    rows = facts(p,doc)
    result = analyze(rows)
    result.update(distances=distances,bank=doc['bank'],plan=pin(p))
    buf = StringIO(newline='')
    out = csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator='\n')
    out.writeheader()
    out.writerows(rows)
    return result,{'analysis.json':encode(result)+b'\n','decisions.csv':buf.getvalue().encode()}


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pin',required=True)
    parser.add_argument('--publish',action='store_true')
    args = parser.parse_args()
    report,blobs = files(args.pin)
    for name,data in blobs.items():
        path = HERE/name
        if args.publish:
            with path.open('xb') as dst:
                dst.write(data)
        need(path.read_bytes().replace(b'\r\n',b'\n')==data,'changed '+name)
    print('analysis',pin(report),report['exposure'],report['difference_vs_current_by_coverage'])
