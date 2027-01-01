"""Read-only evaluation of the original live 413 supervisor on an intermediate actuator gain."""

from pathlib import Path
import argparse
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run460 as fixed
from run460 import d, HERE, h, g, need, source, sha, read, save, canonical, digest
from dose460 import live, branch, PHASES, LIVE
import bridge413 as bridge
import vla_diag_rua_recovery_menu as menu

LIFT = HERE.parent/'codex-443-rua-visual-release'
FLIP = HERE.parent/'codex-444-rua-view-polarity'
sys.path.insert(0,str(LIFT))
import release443 as lift
peer = live.peer
HISTORY = 'a97a84493abe5f29342b5cb92b0180437922ca64789c48718fb904e4a47f26a0'


def history():
    earlier = lift.history()
    for phase in PHASES:
        for batch in d.published(LIFT,phase).values():
            for call in batch['calls']:
                lift.register(earlier,lift.query_key(call['turn']))
    for call in read(FLIP/'plan.json')['registration']:
        lift.register(earlier,call)
    need(digest({k:sorted(v) for k,v in earlier.items()})==HISTORY,'changed historical registrations')
    return earlier


def ident(q,job,packet):
    return dict(control=job['key'],header=q['header'],packet=packet,decision=q['observation']['packets'][1],
                stalled=q['stalled'],key=digest([live.prev.q.VERSION,live.GATE,packet]))


def design(archive, root=None):
    data = d.locked(archive)
    prior = read(LIVE/'plan.json')
    need(own(prior) and peer.gate()==live.GATE and digest(data[1])==fixed.PLAN, 'different prior')
    registered = history()
    calls, questions, seals = {}, {}, {}
    seen = set()
    for phase in PHASES:
        doc = d.published(HERE,phase)
        seals[phase] = digest(d.check(data,phase))
        if root:
            actor = root/phase/'actor'
            fixed.check_actor(actor,data[1])
            need(read(root/phase/'complete')==read(HERE/(phase+'.seal.json')), 'unclosed physical batch')
        _,p = d.resolve(data,phase,'A1')
        calls[phase] = []
        for i,j in enumerate(p['registration']['jobs']):
            trace = doc['L1']['traces'][i]
            k = trace['blocks'][8]['packet']
            obs = doc['observations'][k]
            q = live.question(dict(j,observation=obs))
            if root:
                raw,views = branch.observation(actor,trace,j)
                blob = (actor/'observations'/k).read_bytes()
                packet,frames = live.unpack(blob,q)
                need(raw==obs and views==frames and peer.wire.packet(q['text'],views)==packet,'bad reference packet')
                payload = sha(packet)
            else:
                payload = read(HERE/'live.json')['calls'][phase][i]['packet']
            entry = ident(q,j,payload)
            lift.register(registered,entry)
            need(k not in seen and j['key'] not in questions,'duplicate rendezvous or control')
            seen.add(k)
            calls[phase].append(entry)
            questions[j['key']] = q
    need(len(questions)==16 and [len(calls[k]) for k in PHASES]==[4,12], 'wrong split')
    spec = dict(control=fixed.PLAN, prior=d.P413, history=HISTORY, fixed=seals, gate=peer.gate(),
                reader=source(Path(__file__)), scorer=source(Path(menu.__file__)), calls=calls)
    return data,spec,questions


def own(prior):
    cf = prior['config']
    return (digest(prior)==d.P413 and cf['bridge']==source(Path(bridge.__file__)) and
            cf['reader']==source(Path(live.__file__)) and cf['gate']==live.GATE and cf['media']==peer.SNAPSHOT and
            cf['protocol']==peer.lock() and cf['code']=={k:source(v) for k,v in live.FILES.items()})


def locked(archive,root=None):
    stuff = design(archive,root)
    need(canonical(stuff[1])==canonical(read(HERE/'live.json')), 'changed live registration')
    return stuff


def tally(rows, expected=None):
    vals = {}
    for name in ('clean','half'):
        evidence = [r[name] for r in rows]
        ids = [r['request'] for r in rows] if expected is None else expected
        manifest = dict(expected=ids, options=['keep','long'], audit_only=['short'], default='keep')
        judged = menu.score(manifest, [dict(request=r['request'],**r[name]['branch']) for r in rows])
        verdicts = [x['outcome'] for x in evidence]
        counts = {k:sum(v[k] for v in verdicts) for k in ('strict','low_impact','nominal20','opposite','protected',
                                                          'ever_lost','lost_at_end')}
        counts.update(takeover=sum(x['branch']['selected']=='long' for x in evidence),
                      both=sum(all(r[name]['outcome']['strict'] for r in rows if r['pair']==p)
                               for p in {r['pair'] for r in rows}))
        vals[name] = dict(counts=counts,menu=judged,wait=live.stats([x['model_ns'] for x in evidence]),
                          generation=live.stats([x['generation_ns'] for x in evidence]))
    keys = [(r['pair'],r['side']) for r in rows]
    need(len(keys)==len(set(keys)) and set(keys)=={(p,s) for p,_ in keys for s in (0,1)}, 'unpaired sample')
    both = [r['half']['outcome']['strict'] and r['clean']['outcome']['strict'] for r in rows]
    complete = sum(all(v for (key,_),v in zip(keys,both) if key==p) for p in {t[0] for t in keys})
    vals.update(both_conditions=sum(both), complete_starts=complete)
    return vals


def assess(ctx, phase, doc):
    data,spec,questions = ctx
    prior = read(LIVE/'plan.json')
    fixture = read(live.MODEL/'gate.json')
    need(set(doc)=={'turns','evidence'},'unknown fields')
    base,p = d.resolve(data,phase,'A1')
    ev = doc['evidence']
    gain = g.verify(data[0],base,p,digest(p),ev,digest(ev))
    fixed_doc = d.published(HERE,phase)
    fixed_report = d.audit(data,phase,fixed_doc)
    old = d.published(LIVE,phase)['clean']
    need(digest(fixed_report)==spec['fixed'][phase] and old['evidence']==base[2], 'invalid references')
    originals = d.published(branch.HERE,phase)
    clean_k = data[2][phase][0]['K'][2]
    refs = dict(clean=(clean_k,originals['branches']['clean_retry']),half=(data[2][phase][1],fixed_doc['L1']))
    rows = []
    for i,(j,entry,turn,now,old_call,old_turn,r) in enumerate(zip(p['registration']['jobs'],spec['calls'][phase],
            doc['turns'],gain['rows'],prior['batches'][phase]['clean']['calls'],old['turns'],fixed_report['rows'],strict=True)):
        need(now['matched_prefix'] and now['changed_ticks']=={'direct':0,'skill':40} and
             (j['pair'],j['side'])==(r['pair'],r['side']), 'wrong intervention or request')
        row = dict(request=j['request'],pair=j['pair'],side=j['side'],dx_um=r['dx_um'])
        old_q = live.question(dict(j,observation=originals['decisions'][old_call['decision']]))
        for name,k,q,ans,e,grade in [('clean',old_call,old_q,old_turn,base[2],now['clean']),
                                      ('half',entry,questions[j['key']],turn,ev,now['gain'])]:
            rec,tr = e['ledger']['records'][i],e['traces'][i]
            obs = q['observation']
            v = peer.src.check_turn(ans,q['text'],obs['images'],'feedback',fixture)
            need(type(v) is bool and ident(q,rec['binding'],ans['packet'])==k and
                 [tr['blocks'][b]['packet'] for b in (6,8)]==obs['packets'] and
                 ans['wait_ns']<tr['blocks'][8]['upper_ns'], 'not bound to the live response')
            retry = v==k['stalled']
            live.check_branch(rec['binding'],rec,tr,refs[name][int(retry)],i,retry)
            scores = r[name]
            need(grade==scores['L' if retry else 'K'],'wrong physical outcome')
            choice = dict(options={'keep':scores['K']['strict'],'long':scores['L']['strict']},
                          audit_only={'short':scores['S']['strict']},selected='long' if retry else 'keep',actual=grade['strict'])
            row[name] = dict(outcome=grade,branch=choice,model_ns=ans['wait_ns'],generation_ns=ans['ns'],
                             asked_stall=k['stalled'],answer=v)
        rows.append(row)
    expected = [j['request'] for j in p['registration']['jobs']]
    return dict(summary=tally(rows,expected),transport=gain['transport'],rows=rows)


def check(ctx,phase):
    import bridge460
    auth = read(HERE/('live-'+phase+'.release.json'))
    need(auth==bridge460.authorize(ctx,phase,auth['supervisor']), 'changed live release')
    seal = read(HERE/('live-'+phase+'.seal.json'))
    doc = d.published(HERE,'live-'+phase)
    report = assess(ctx,phase,doc)
    need(digest(report)==seal['report'],'wrong live seal')
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('scope',choices=(*PHASES,'both'))
    args = cli.parse_args()
    ctx = locked(args.archive)
    parts = [check(ctx,phase) for phase in (PHASES if args.scope=='both' else [args.scope])]
    summary = tally([r for part in parts for r in part['rows']])
    for k in ('clean','half'):
        summary[k]['menu'].pop('rows')
    print(canonical(summary))
    print('reports',list(map(digest,parts)))
