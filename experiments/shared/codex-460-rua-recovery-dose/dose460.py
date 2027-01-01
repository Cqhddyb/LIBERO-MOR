"""Paired action-set audit, using the original 403/416 host and 404/406/413/416 evidence.

This module reads and scores; the plan reserves identities, not permission to run them.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LIVE = HERE.parent/'codex-413-rua-live-takeover'
GAIN = HERE.parent/'codex-416-rua-translation-gain'
sys.path[:0] = [str(LIVE),str(GAIN)]
import live413 as live
from live413 import branch, h, need, canonical, digest, read, save, sha, source
import vla_diag_rua_gain as g

OLD = branch.OLD
LONG = branch.HERE
PHASES = ('pilot','rest')
ORDER = ('S0','S1','L1')
SOURCES = {'direct.py':OLD/'direct.py','short.py':HERE/'short.py','retry.py':LONG/'retry.py'}
P413 = '26ae054cff786248d247b76cc7c089f4e35e1ad1050302643e53d7039cafea9f'
P406 = 'e7157472748f714017a8396938a5ba0281af7ab494c91855365f2927d5e09160'


def published(folder, phase):
    seal = read(folder/(phase+'.seal.json'))
    raw = gzip.decompress((folder/(phase+'.json.gz')).read_bytes())
    data = json.loads(raw)
    need(raw==(canonical(data)+'\n').encode('ascii') and digest(data)==seal['evidence'], 'wrong original')
    return data


def preview(cat, p):
    # The original clean seal, including wall times, is unknown before the short arm runs.
    # It can change a batch pin, never a control key.
    actor = dict(p['actor'],protocol=g.VERSION)
    return h.pairs.registration(cat,digest(actor),p['ids'])


def clean(plan, ev):
    return (plan,digest(plan),ev,digest(ev))


def keys(reg):
    return [j['key'] for j in reg['jobs']]


def design(archive):
    cat = h.catalog(archive)
    motor = read(OLD/'fit.json')
    long = read(LONG/'design.json')
    upper = read(LIVE/'plan.json')
    need(digest(motor)==branch.old.FIT and digest(long)==P406 and digest(upper)==P413,
         'changed motor or prior plan')
    files = {k:source(p) for k,p in SOURCES.items()}
    out = dict(version='matched-recovery-dose-v1', motor=branch.old.FIT, gain=g.sources(),
               code=files, reader=source(Path(__file__)), order=list(ORDER), phases={})
    before, fresh, historical = {}, [], []
    for phase, indices in branch.PHASES.items():
        group = ['400-'+str(i) for i in indices]
        def frozen(code):
            return h.freeze(cat,group,source(code),files['direct.py'],branch.old.FIT,20)
        k = frozen(OLD/'hybrid.py')
        s = frozen(HERE/'short.py')
        l = frozen(LONG/'retry.py')
        a = upper['batches'][phase]['clean']['plan']
        need(l==long['plans'][phase]['clean_retry'] and a['ids']==group and
             a['actor']['upper']==source(LIVE/'upper.py') and a['actor']['skill']==files['direct.py']
             and a['actor']['config']==digest(upper['config']), 'prior identity drift')
        orig = {d:published(d,phase) for d in (OLD,LONG,LIVE,GAIN)}
        bases = {arm:clean(p,ev) for arm,p,ev in [('K',k,orig[OLD]['hybrid']),
                   ('L',l,orig[LONG]['branches']['clean_retry']), ('A',a,orig[LIVE]['clean']['evidence'])]}
        half = {arm:g.freeze(cat,base) for arm,base in bases.items()}
        old_gain = orig[GAIN]['hybrid']
        g.verify(cat,bases['K'],half['K'],digest(half['K']),old_gain,digest(old_gain))
        before[phase] = (bases,old_gain)
        reg = {'S0':s['registration'],'S1':preview(cat,s),'L1':half['L']['registration'],
               'A1':half['A']['registration']}
        past = [*orig[OLD].values(), *orig[LONG]['branches'].values(), *orig[GAIN].values(),
                *(v['evidence'] for v in orig[LIVE].values())]
        for e in past:
            historical.extend(keys(e['ledger']['registration']))
        for r in reg.values():
            fresh.extend(keys(r))
        out['phases'][phase] = dict(short=s, gain={k:digest(p) for k,p in half.items()},
               anchors={d.name:digest(v) for d,v in orig.items()}, new={arm:keys(r) for arm,r in reg.items()})
    need(len(fresh)==len(set(fresh))==64 and len(historical)==len(set(historical))==144
         and not set(fresh)&set(historical), 'collision with another control')
    out['protected'] = digest(sorted(historical))
    return cat, out, before


def locked(archive):
    data = design(archive)
    need(canonical(data[1])==canonical(read(HERE/'plan.json')), 'changed recovery design')
    return data


def resolve(data,phase,arm,short=None):
    cat, design, info = data
    entry = design['phases'][phase]
    if arm=='S0':
        return None, entry['short']
    need(arm in ('K1','S1','L1','A1'), 'unknown arm')
    base = clean(entry['short'],short) if arm=='S1' else info[phase][0][arm[0]]
    p = g.freeze(cat,base)
    if arm!='S1':
        need(digest(p)==entry['gain'][arm[0]], 'different prior')
    if arm!='K1':
        need(keys(p['registration'])==entry['new'][arm], 'changed gain control keys')
    return base,p


def cell(ev,i):
    return ev['ledger']['records'][i]['signals'],ev['traces'][i]


def blocks(head,arm):
    need(len(head)==14 and arm in ('K','S','L'), 'invalid plan')
    at = {'K':8,'S':7,'L':6}[arm]
    return head[:8]+head[at:at+6]


def fixed(t, original, arm, proposed=None):
    n = 10 if arm=='K' else 8
    tags = [b['writer'] for b in t['blocks']]
    need(tags==['skill']*n+['direct']*(14-n) and len(t['grants'])==n, 'handback mismatch')
    indices = blocks([b['applied'] for b in original['blocks']],arm)
    seen = ([b['applied'] for b in t['blocks']] if proposed is None else
            [b['proposed'] for b in proposed['blocks']])
    need(indices==seen, 'correction offset, tail or proposal changed')


def opportunity(k,s,l):
    need(all(type(x) is bool for x in (k,s,l)), 'unknown branch is not failure')
    if k and l:
        return 'either'
    if k or l:
        return 'keep_only_in_menu' if k else 'long_only_in_menu'
    return 'only_short' if s else 'none_of_three'


def compare(left,right):
    need(len(left)==len(right)>0, 'unpaired branches')
    return dict(saved=[sum(y and not x for x,y in zip(left,right)),left.count(False)],
                harmed=[sum(x and not y for x,y in zip(left,right)),left.count(True)])


def summarize(rows):
    index = {(r['pair'],r['side']):r for r in rows}
    groups = sorted({k[0] for k in index})
    need(groups and len(index)==len(rows)==2*len(groups) and set(index)=={(g,s) for g in groups for s in (0,1)},
         'missing or duplicated side')
    result = dict(starts=len(groups),requests=len(rows),arms={},menu={})
    for cond in ('clean','half'):
        def bits(arm):
            return [r[cond][arm]['strict'] for r in rows]
        result['menu'][cond] = dict(Counter(opportunity(*(r[cond][a]['strict'] for a in 'KSL')) for r in rows))
        for arm in 'KSL':
            scores = [r[cond][arm] for r in rows]
            hits = {k:sum(x[k] for x in scores) for k in ('strict','low_impact','nominal20','released20','relation20',
                                                        'opposite','protected','ever_lost','lost_at_end')}
            hits['both'] = sum(all(index[g,s][cond][arm]['strict'] for s in (0,1)) for g in groups)
            result['arms'][arm+'_'+cond] = dict(**hits,vs_keep=compare(bits('K'),bits(arm)))
    result['both_conditions'] = {a:sum(r['clean'][a]['strict'] and r['half'][a]['strict'] for r in rows) for a in 'KSL'}
    return result


def audit(data,phase,doc):
    cat,design,info = data
    bases,k1 = info[phase]
    need(set(doc)=={*ORDER,'observations'}, 'incomplete or unexpected branches')
    samples = {'K1':k1,**{a:doc[a] for a in ORDER if a!='S0'}}
    results, timings, observations = {}, {}, set()
    for a,e in samples.items():
        base,p = resolve(data,phase,a,doc['S0'])
        result = g.verify(cat,base,p,digest(p),e,digest(e))
        need(all(r['matched_prefix'] and r['unchanged_proposals'] and r['changed_ticks']=={'skill':40,'direct':0}
                 for r in result['rows']), 'unmatched or incorrect gain')
        results[a[0]] = result['rows']
        timings[a[0]] = result['transport']
    clean_arms = {'K':bases['K'][2],'S':doc['S0'],'L':bases['L'][2]}
    rows = []
    for i,j in enumerate(clean_arms['K']['ledger']['registration']['jobs']):
        head = cell(clean_arms['K'],i)[1]
        for key in 'KSL':
            first, second = clean_arms[key],samples[key+'1']
            branch.match(cell(clean_arms['K'],i),cell(first,i),160)
            branch.match(cell(k1,i),cell(second,i),160)
            fixed(cell(first,i)[1],head,key)
            fixed(cell(second,i)[1],head,key,second['proposals'][i])
            need((results[key][i]['pair'],results[key][i]['side'])==(j['pair'],j['side']), 'different instruction')
        raw = cell(doc['L1'],i)[1]['blocks']
        key = raw[8]['packet']
        obs = doc['observations'][key]
        need(set(obs)=={'packets','images','dx_um'} and obs['packets']==[raw[t]['packet'] for t in (6,8)] and
             key not in observations and type(obs['dx_um']) is int and abs(obs['dx_um'])<1000000 and
             len(obs['images'])==3 and all(h.valid(v) for v in obs['images']), 'invalid decision observation')
        observations.add(key)
        rows.append(dict(pair=j['pair'],side=j['side'],dx_um=obs['dx_um'],
                         clean={a:results[a][i]['clean'] for a in 'KSL'},half={a:results[a][i]['gain'] for a in 'KSL'}))
    need(observations==set(doc['observations']), 'extra observation')
    return dict(summary=summarize(rows),timing=timings,rows=rows)


def check(data,phase):
    doc = published(HERE,phase)
    report = audit(data,phase,doc)
    need(digest(report)==read(HERE/(phase+'.seal.json'))['report'], 'report drift')
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('operation',choices=('freeze','pilot','rest','both'))
    opt = parser.parse_args()
    data = design(opt.archive) if opt.operation=='freeze' else locked(opt.archive)
    if opt.operation=='freeze':
        save(HERE/'plan.json',data[1])
        print('design',digest(data[1]))
    else:
        parts = [check(data,k) for k in (PHASES if opt.operation=='both' else [opt.operation])]
        print('parts',list(map(digest,parts)))
        print(canonical(summarize([r for p in parts for r in p['rows']])))
