"""Only score already executed 403 branch triples. Never import or run an external actor."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import effect467 as core
from effect467 import d, e, cli, read, digest, need


VERSION = 'verified-osc-branch-triple-v1'


def check_plan(cat,plans,pin):
    need(type(plans) is dict and set(plans)==set('KLA') and digest(plans)==pin, 'wrong independent triple pin')
    reference = plans['K']
    a = reference['actor']
    need(a['chunk']==20 and a['skill'] is not None and reference['ids'] and
         all(k.startswith('400-') for k in reference['ids']), 'need reference push and 20-step skill')
    for p in plans.values():
        d.h.check_plan(cat,p,digest(p))
        need(p['ids']==reference['ids'] and p['actor']['chunk']==20 and p['actor']['skill']==a['skill'],
             'unmatched groups, skill or horizon')
    need(len({digest(p['actor']) for p in plans.values()})==3, 'three distinct actor commitments required')
    return {s['id']:s for s in d.h.pairs.select(cat,reference['ids'])}


def evaluate(cat,plans,pin,bundle,seal,store):
    starts = check_plan(cat,plans,pin)
    need(type(bundle) is dict and set(bundle)==set('KLA') and digest(bundle)==seal,'wrong independent evidence seal')
    # Only read the trusted organizer store, after verifying every job in the original host.
    for k,p in plans.items():
        d.h.verify(cat,p,digest(p),bundle[k],digest(bundle[k]))
    need(store.is_absolute() and store.resolve(strict=True)==store and store.is_dir() and
         not store.is_relative_to(d.h.ROOT) and not (store/'STOP').exists(),'private read-only store required')
    jobs = plans['K']['registration']['jobs']
    rows,spent = [],set()
    for i,j in enumerate(jobs):
        start,side = starts[j['pair']],j['side']
        # Identify the *executed writer*. No assertion that any particular VLM chose it.
        pick = 'L' if bundle['A']['traces'][i]['blocks'][8]['writer']=='direct' else 'K'
        rs,ts,g = core.units(start,side,'clean',i,bundle,pick,spent)
        tapes = {}
        for k in 'KLA':
            path = store/rs[k]['binding']['key']
            need(all((path/f).resolve(strict=True)==path/f and (path/f).is_file() for f in
                   ('issued.spent','trace.json','replay.spent','measured.json','input.bddl','applied.bin'))
                 and (path/'applied.bin').stat().st_size==e.N*28, 'bad private artifact')
            tapes[k] = core.extract(store,bundle[k],i)
        need(tapes[pick]==tapes['A'], 'actual tape differs from the claimed branch')
        delta = {k:e.differences(tapes['K'],tapes[k],ts['K'],ts[k]) for k in 'LA'}
        effects = {k:e.response(ts['K'],ts[k],rs['K']['signals'],rs[k]['signals'],delta[k],target=2) for k in 'LA'}
        rows.append(dict(id=j['pair']+':'+str(side),request=j['request'],pick=pick,grade=g,delta=delta,effects=effects,
                         live_returns=len(ts['A']['grants'])))
    need(len(rows)==len(starts)*2 and len(spent)==len(rows)*3,'incomplete triples')
    l,a = core.counts(rows,'L'),core.counts(rows,'A')
    summary = dict(decisions=len(rows),live_returns=sum(r['live_returns'] for r in rows),
                   early_direct=sum(r['pick']=='L' for r in rows),baseline_strict=sum(r['grade']['K']['strict'] for r in rows),
                   alternative=l,live=a,opportunities=l['rescued'],rescued=a['rescued'],vulnerable=l['harmed'],harmed=a['harmed'])
    return dict(version=VERSION,plan=pin,evidence=seal,starts=len(starts),requests=len(rows),prior_executions=len(spent),
                new_executions=0,summary={'submitted':summary},rows=rows,pace=None)


def card(doc,output=None):
    example = doc['version']=='matched-motion-reach-v1'
    need((digest(doc)==core.REPORT_PIN if example else doc['version']==VERSION),'unrecognized report')
    if output:
        cli.save(output,doc)
    return dict(panel='handover',protocol=doc['version'],example=example,certified=False,clock='lockstep',
                starts=doc['starts'],requests=doc['requests'],executions=doc['prior_executions'],
                outcomes=doc['summary'],report_sha256=digest(doc))


def score(args):
    cat = cli.catalog('pairs',args.pairs_zip)
    return card(evaluate(cat,read(args.plan),args.pin,read(args.evidence),args.seal,args.store),args.out)


def text_card(item):
    title = ('Archived Qwen3-VL-8B-Instruct decisions' if item['example'] else 'Submitted controller branches')
    out = [title+' | matched OSC control, 20 Hz lockstep, not deployment Pace',
           f"{item['starts']} starts, {item['requests']} instructions, {item['executions']} archived executions. No new runs."]
    def rate(x,n):
        return f'{x}/{n}' if n else 'n/a'
    for key,r in item['outcomes'].items():
        actual,alt = r['live'],r['alternative']
        n = r['decisions']
        out.append(f"{key}: {r['live_returns']} skill returns | early direct {r['early_direct']}/{n} | "
                   f"strict continue {r['baseline_strict']}/{n}, take over {alt['strict']}/{n}, observed {actual['strict']}/{n}")
        out.append(f"  Observed vs continue: numerical changes {sum(actual['first_action'].values())}/{n}, "
                   f"target responses {actual['target_response']['1000']}/{n}, "
                   f"rescued {rate(r['rescued'],r['opportunities'])}, harmed {rate(r['harmed'],r['vulnerable'])}")
        hist = alt['confirmation_after_decision_ms']
        out.append(f"  Take over vs continue: sustained 1 mm response {sum(hist.values())}/{n}, "
                   f"confirmed within 20 ticks {sum(v for k,v in hist.items() if int(k)<=1000)}/{n} (simulation time)")
    return '\n'.join([*out,'Report SHA-256: '+item['report_sha256']])
