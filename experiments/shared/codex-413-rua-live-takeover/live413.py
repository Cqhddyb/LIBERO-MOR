"""Live constrained supervisor. Derive eligibility from closed references, not their decisions."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parent/'codex-407-rua-retry-supervisor'
REVERSED = HERE.parent/'codex-411-rua-code-position-factorial'
sys.path.insert(0,str(ORIGINAL))
import supervisor407 as prev
from supervisor407 import (MODEL,GATE,h,peer,branch,need,digest,canonical,read,save,sha,source,stats)

VERSION = 'live-progress-without-action-menu-v1'
ORDER = dict(pilot=['clean','stall'],rest=['stall','clean'])
FILES = {'direct.py':branch.OLD/'direct.py','stall.py':branch.HERE/'stall.py','upper.py':HERE/'upper.py'}
SKILLS = dict(clean='direct.py',stall='stall.py')
SIZE = 256*256*3


def asks_stall(index,side):
    return side==(index%4)//2


def prompt(text,dx_um,stalled):
    need(type(dx_um) is int and type(stalled) is bool,'invalid measurement')
    claim = ('The robot hand barely moved in depth during this interval.' if stalled else
             'The robot hand made substantial progress in depth during this interval.')
    return (f'User: {text}.\nYou monitor a robot pushing an object. Images in order: front before the last '
            '40 control steps, front now, wrist now. Normally the hand moves several centimeters along the '
            f'depth axis in this interval. Measured absolute change of hand depth: {abs(dx_um)/1000:.3f} mm.\n'
            f'Statement: {claim}\nReturn one JSON object whose only key is "feedback" and whose boolean '
            'value is the truth value of that statement. No explanation or Markdown.')


def question(row):
    index,side = int(row['pair'].split('-')[1]),row['side']
    text = h.pairs.reference.generate(index,side)[0]['instruction']
    obs = row['observation']
    stalled = asks_stall(index,side)
    query = prompt(text,obs['dx_um'],stalled)
    return dict(instruction=text,observation=obs,stalled=stalled,text=query,
                header=sha(peer.wire.header(query,obs['images'])))


def unpack(blob,q):
    """The only image source at issue time is the current episode, not an old reference file."""
    obs = q['observation']
    raw = q['instruction'].encode('utf8')
    prefix = len(raw).to_bytes(4,'little')+raw
    length = len(prefix)+2*SIZE+36
    pair = blob[:length],blob[length:]
    need(len(blob)==2*length and all(p.startswith(prefix) for p in pair) and
         list(map(sha,pair))==obs['packets'],'observations do not match the reserved live query')
    a,b = [struct.unpack_from('<f',p,length-36)[0] for p in pair]
    dx = round((b-a)*1e6)
    frames = [p[len(prefix):len(prefix)+SIZE] for p in pair]+[pair[1][-36-SIZE:-36]]
    text = prompt(q['instruction'],dx,q['stalled'])
    need(dx==obs['dx_um'] and text==q['text'] and list(map(sha,frames))==obs['images'],'sensor drift')
    return peer.wire.packet(text,frames),frames


def disjoint(spec):
    old = read(ORIGINAL/'plan.json')['registration']+read(REVERSED/'plan.json')['registration']
    earlier = read(MODEL/'turns.json')+sum(read(prev.OTHER/'plan.json')['phases'].values(),[])
    turns = [r for p in spec['batches'].values() for b in p.values() for r in b['calls']]
    for name in ('key','packet','header','decision'):
        keys = {r[name] for r in turns}
        need(len(keys)==len(turns)==32 and all(map(h.valid,keys)), 'missing or repeated '+name)
        if name!='decision':
            need(not keys & {r[name] for r in old+earlier if name in r}, 'duplicate old '+name)


def design(archive,private=None):
    cat = h.catalog(archive)
    ancestor,physical,_ = prev.locked(archive,private)
    need(digest(ancestor)=='d2b56bc4cfa90fee7a000010c21ac5078a315249904155d4e385b7342cf31a32' and
         digest(read(REVERSED/'plan.json'))=='2b2c84459b0af3fb36a4e33280081e8633bf2f21b43d8336e05b86f545927eeb',
         'different reference inputs')
    book = {(r['pair'],r['side'],r['condition']):r for r in physical['rows']}
    prior = read(branch.HERE/'design.json')['plans']
    used = {j['key'] for a in prior.values() for p in a.values() for j in p['registration']['jobs']}
    used.update(j['key'] for a in branch.old.plans(cat).values() for p in a.values() for j in p['registration']['jobs'])
    need(len(used)==80,'expected all old control keys')
    if not private:
        old = read(HERE/'plan.json')
    code = {k:source(p) for k,p in FILES.items()}
    config = dict(version=VERSION,motor=branch.old.FIT,gate=GATE,media=peer.SNAPSHOT,protocol=peer.lock(),
                  code=code,reader=source(Path(__file__)),bridge=source(HERE/'bridge413.py'))
    batches,questions = {},{}
    for phase,order in ORDER.items():
        batches[phase] = {}
        ids = prior[phase]['stall_keep']['ids']
        for cond in order:
            plan = h.freeze(cat,ids,code['upper.py'],code[SKILLS[cond]],digest(config),20)
            calls = []
            for i,j in enumerate(plan['registration']['jobs']):
                key = j['key']
                need(key not in used, 'repeated control')
                used.add(key)
                q = question(book[j['pair'],j['side'],cond])
                decision = q['observation']['packets'][1]
                if private:
                    packet = sha(unpack((private/'observations'/decision).read_bytes(),q)[0])
                else:
                    packet = old['batches'][phase][cond]['calls'][i]['packet']
                calls.append(dict(header=q['header'],packet=packet,decision=decision,
                                  key=digest([prev.q.VERSION,GATE,packet]),control=key,stalled=q['stalled']))
                questions[key] = q
            batches[phase][cond] = dict(plan=plan,calls=calls)
    spec = dict(config=config,order=ORDER,physical=digest(physical),batches=batches)
    need(len(used)==112 and len(questions)==32, 'incomplete panel')
    disjoint(spec)
    return cat,spec,book,questions


def locked(archive,private=None):
    data = design(archive,private)
    need(canonical(data[1])==canonical(read(HERE/'plan.json')), 'changed plan')
    return data


def permit(spec,phase,issuer):
    need(h.valid(issuer) and phase in ORDER,'invalid issuer or phase')
    jobs = spec['batches'][phase]
    return dict(plan=digest(spec),issuer=issuer,phase=phase,order=ORDER[phase],
                batches={k:digest(v) for k,v in jobs.items()},count=sum(len(v['calls']) for v in jobs.values()))


def originals(phase):
    def load(folder):
        doc = json.loads(gzip.decompress((folder/(phase+'.json.gz')).read_bytes()))
        need(digest(doc)==read(folder/(phase+'.seal.json'))['evidence'],'reference drift')
        return doc
    return dict(clean_keep=load(branch.OLD)['hybrid'], **load(branch.HERE)['branches'])


def check_branch(j,r,t,ref,i,retry):
    base,tr = ref['ledger']['records'][i],ref['traces'][i]
    need(all(j[k]==base['binding'][k] for k in j if k!='key') and base['signals']==r['signals'] and
         all(t[k]==tr[k] for k in ('screen','commands','states','raw','grants')) and
         all(all(x[k]==y[k] for k in ('packet','writer','at','applied','selected'))
             for x,y in zip(t['blocks'],tr['blocks'],strict=True)), 'live trajectory differs from previous branch')
    n = 8 if retry else 10
    need([x['writer'] for x in t['blocks']]==['skill']*n+['direct']*(14-n) and len(t['grants'])==n,
         'actual handback differs')


def summarize(rows):
    req = {(r['pair'],r['side']) for r in rows}
    starts = {p for p,_ in req}
    indexed = {(r['pair'],r['side'],r['condition']):r for r in rows}
    need(starts and len(indexed)==len(rows)==4*len(starts) and
         set(indexed)=={(s,j,c) for s in starts for j in (0,1) for c in SKILLS}, 'incomplete panel')
    def counts(subset):
        out = {}
        for cond in SKILLS:
            g = [r for r in subset if r['condition']==cond]
            def opportunities(k):
                relevant = [r for r in g if r[k] is not None]
                return [sum(r[k] for r in relevant),len(relevant)] if relevant else None
            out[cond] = dict(n=len(g),rescue=opportunities('rescue'),damage=opportunities('damage'),
                             **{k:sum(r[k] for r in g) for k in ('takeover','strict','low_impact','correct','yes')})
        return out
    def both(key,attributes):
        return all(indexed[key+(c,)][attributes] for c in SKILLS)
    def paired(k):
        return dict(requests=sum(both(key,k) for key in req),
                    starts=sum(all(both((s,j),k) for j in (0,1)) for s in starts))
    totals = Counter()
    for r in rows:
        totals.update(r['transport'])
    totals.update(switch_to_direct=len(rows),early_takeover=sum(r['takeover'] for r in rows),
                  model_wait_ns=sum(r['model_wait_ns'] for r in rows),generation_ns=sum(r['generation_ns'] for r in rows))
    return dict(starts=len(starts),requests=len(req),episodes=len(rows),stats=counts(rows),
                by_statement={k:counts([r for r in rows if r['statement']==k]) for k in ('stalled','progress')},
                paired_decision=paired('correct'),paired_completion=paired('strict'),transport=dict(totals),
                exchange=stats([r['model_wait_ns'] for r in rows]),generation=stats([r['generation_ns'] for r in rows]),
                rows=rows)


def assess(data,phase,doc):
    cat,spec,book,questions = data
    prior = originals(phase)
    fixture = read(MODEL/'gate.json')
    need(set(doc)==set(SKILLS),'missing condition')
    rows = []
    starts = {s['id']:s for s in cat['starts']}
    for cond in ORDER[phase]:
        bundle = spec['batches'][phase][cond]
        plan = bundle['plan']
        part = doc[cond]
        ev = part['evidence']
        need(set(part)=={'turns','evidence'} and set(ev)=={'plan','ledger','traces'}, 'unexpected fields')
        result = h.verify(cat,plan,digest(plan),ev,digest(ev))
        for i,(j,k,turn,t,r,grade) in enumerate(zip(plan['registration']['jobs'],bundle['calls'],part['turns'],
                ev['traces'],ev['ledger']['records'],result['report']['rows'],strict=True)):
            q = questions[j['key']]
            base = book[j['pair'],j['side'],cond]
            ans = peer.src.check_turn(turn,q['text'],q['observation']['images'],'feedback',fixture)
            need(type(ans) is bool and turn['packet']==k['packet'] and turn['header']==k['header'] and
                 [t['blocks'][i]['packet'] for i in (6,8)]==q['observation']['packets'] and
                 turn['wait_ns']<t['blocks'][8]['upper_ns'], 'call not bound to live decision or clock')
            retry = ans==k['stalled']
            action = 'retry' if retry else 'keep'
            check_branch(j,r,t,prior[cond+'_'+action],i,retry)
            verdict = grade['assigned']
            need(verdict['strict']==base[action]['strict'] and verdict['low_impact']==base[action]['low_impact'],
                 'measured verdict differs')
            keep,alt = base['keep']['strict'],base['retry']['strict']
            good = verdict['strict']
            rows.append(dict(pair=j['pair'],side=j['side'],condition=cond,statement='stalled' if k['stalled'] else 'progress',
                             yes=ans,takeover=retry,correct=retry==(cond=='stall'),strict=good,low_impact=verdict['low_impact'],
                             protected=verdict['first_other'] is not None,opposite=grade['swapped_read_only']['strict'],
                             rescue=good if alt and not keep else None,damage=not good if keep and not alt else None,
                             model_wait_ns=turn['wait_ns'],generation_ns=turn['ns'],
                             transport=h.audit(starts[j['pair']],plan['actor'],r,t)))
    return summarize(rows)


def check(data,phase):
    release = read(HERE/(phase+'.release.json'))
    need(release==permit(data[1],phase,release['issuer']), 'wrong permission')
    payload = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(payload)
    need(payload==(canonical(doc)+'\n').encode('ascii'), 'noncanonical evidence')
    report = assess(data,phase,doc)
    need(read(HERE/(phase+'.seal.json'))==dict(evidence=digest(doc),report=digest(report)), 'result drift')
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',type=Path)
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--release',choices=ORDER)
    mode.add_argument('--verify',choices=(*ORDER,'both'))
    cli.add_argument('--issuer')
    opt = cli.parse_args()
    if opt.freeze:
        data = design(opt.archive,opt.freeze)
        save(HERE/'plan.json',data[1])
    else:
        data = locked(opt.archive)
    if opt.release:
        if opt.release=='rest':
            check(data,'pilot')
        save(HERE/(opt.release+'.release.json'),permit(data[1],opt.release,opt.issuer))
    if opt.verify:
        phases = ORDER if opt.verify=='both' else [opt.verify]
        summaries = [check(data,p) for p in phases]
        report = summarize([r for a in summaries for r in a['rows']])
        print(digest(report),canonical({k:v for k,v in report.items() if k!='rows'}))
    else:
        print(digest(data[1]),len(data[3]))
