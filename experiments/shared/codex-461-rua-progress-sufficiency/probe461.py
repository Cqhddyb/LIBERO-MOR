"""Decision probe: descriptive progress vs forecast of uncorrected completion.

Only the organizer can turn answers into actions and score against held-back continuations.
The reader does not start a simulator, execute a policy or contact an inference service.
"""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-460-rua-recovery-dose'
sys.path[:0] = [str(HERE),str(PREV)]
import live460 as old
import recovery460 as recovery
from live460 import live, peer, d, digest, read, save, sha, source, need, canonical

VERSION = 'handback-progress-sufficiency-v1'
CELLS = ('P+','P-','F+','F-')
MODES = ('clean','half')
GATE = live.GATE
MODEL = live.MODEL


def question(q,cell):
    """The user request, sensor value, image roles and output grammar do not change."""
    need(cell in CELLS, 'unknown intervention')
    text = live.prompt(q['instruction'],q['observation']['dx_um'],cell.endswith('-'))
    if cell[0]=='P':
        return text
    before,sep,rest = text.partition('\nStatement: ')
    need(sep and '\nReturn ' in rest,'missing statement')
    prefix = 'Continuing the original push as planned without any correction will '
    claim = prefix+('not ' if cell=='F-' else '')+'be enough to finish the requested task.'
    return before+sep+claim+'\n'+rest.split('\n',1)[1]


def history():
    seen = old.history()
    for calls in read(PREV/'live.json')['calls'].values():
        for call in calls:
            old.lift.register(seen,call)
    need({k:len(v) for k,v in seen.items()}==dict(key=484,header=612,packet=592),'history drift')
    return seen


def payload(job,frames):
    images = frames[job['decision']]
    need(list(map(sha,images))==job['images'],'wrong three images')
    return images


def packet(job,frames):
    return peer.wire.packet(job['text'],payload(job,frames))


def design(archive,roots=None):
    ctx = old.locked(archive)
    need(digest(ctx[1])==recovery.DESIGN and peer.gate()==GATE,'changed baseline')
    plan413 = read(old.LIVE/'plan.json')
    seen = history()
    historical = digest({k:sorted(v) for k,v in seen.items()})
    subjects,jobs,frames,used = [],[],{},set()
    for phase,published in zip(old.PHASES,recovery.LIVE,strict=True):
        measured = old.check(ctx,phase)
        need(digest(measured)==published,'different 460 report')
        original = d.published(old.LIVE,phase)['clean']
        disturbed = d.published(PREV,'live-'+phase)
        observations = d.published(old.branch.HERE,phase)['decisions']
        for i,row in enumerate(measured['rows']):
            for mode in MODES:
                if mode=='clean':
                    k = plan413['batches'][phase]['clean']['calls'][i]
                    q = live.question(dict(row,observation=observations[k['decision']]))
                    turn = original['turns'][i]
                else:
                    k = ctx[1]['calls'][phase][i]
                    q = ctx[2][k['control']]
                    turn = disturbed['turns'][i]
                point = k['decision']
                need(point not in used and q['header']==k['header']==turn['header'] and
                     q['observation']['packets'][1]==point and k['packet']==turn['packet'], 'wrong source call')
                used.add(point)
                if roots is not None:
                    base = roots[0]/phase if mode=='clean' else roots[1]/('live-'+phase)
                    blob = (base/'actor'/'spool'/point/'input').read_bytes()
                    wire,frames[point] = live.unpack(blob,q)
                    need(sha(wire)==k['packet'],'not the archived live observation')
                cell0 = 'P-' if k['stalled'] else 'P+'
                here = dict(request=row['request'],pair=row['pair'],side=row['side'],condition=mode,
                            point=point,original=cell0,answer=turn['value'],dx_um=q['observation']['dx_um'],
                            options=row[mode]['branch']['options'],mapping={})
                for cell in CELLS:
                    text = question(q,cell)
                    images = q['observation']['images']
                    header = sha(peer.wire.header(text,images))
                    here['mapping'][cell] = header
                    if cell==cell0:
                        need(text==q['text'] and header==k['header'],'changed live question')
                    else:
                        jobs.append(dict(text=text,images=images,header=header,decision=point,cell=cell))
                subjects.append(here)
    jobs.sort(key=lambda x:digest([VERSION,x['header']]))
    need(len(subjects)==32 and len(jobs)==96 and Counter(j['cell'] for j in jobs)==
         {'P+':16,'P-':16,'F+':32,'F-':32},'incorrect factorial sizes')
    if roots is None:
        saved = read(HERE/'plan.json')['registration']
    registration = []
    for i,j in enumerate(jobs):
        raw = sha(packet(j,frames)) if roots is not None else saved[i]['packet']
        key = digest([live.prev.q.VERSION,GATE,raw])
        entry = dict(header=j['header'],packet=raw,key=key)
        old.lift.register(seen,entry)
        registration.append(entry)
    actor = dict(gate=GATE,media=peer.SNAPSHOT,protocol=peer.lock())
    spec = dict(version=VERSION,source=source(Path(__file__)),prior=recovery.DESIGN,rows=list(recovery.LIVE),
                actor=actor,history=historical,points=digest(subjects),jobs=digest(jobs),registration=registration)
    return spec,subjects,jobs,frames


def locked(archive,roots=None):
    data = design(archive,roots)
    need(canonical(data[0])==canonical(read(HERE/'plan.json')),'changed subjects, source or questions')
    return data


def authorize(spec,issuer):
    reg = live.prev.authorize(spec,issuer)
    return dict(reg,service=digest([GATE,[k['key'] for k in spec['registration']]]))


def tally(points,answers):
    """Use fixed physical options. Join original answers exactly once; never re-label consultations."""
    index = {(r['pair'],r['side'],r['condition']):r for r in points}
    starts = sorted({p for p,_,_ in index})
    need(starts and len(index)==len(points) and set(index)=={(p,i,c) for p in starts for i in (0,1) for c in MODES},
         'missing or repeated side')
    need(len({r['request'] for r in points})==2*len(starts) and
         all(index[p,i,'clean']['request']==index[p,i,'half']['request'] for p in starts for i in (0,1)),
         'unmatched instruction')
    all_keys,merged = set(),dict(answers)
    for r in points:
        m = r['mapping']
        need(set(m)==set(CELLS) and len(set(m.values()))==4 and not all_keys.intersection(m.values())
             and r['original'] in ('P+','P-') and m[r['original']] not in merged, 'mixed or repeated answer')
        all_keys.update(m.values())
        merged[m[r['original']]] = r['answer']
    need(set(merged)==all_keys and all(type(v) is bool for v in merged.values()),'missing, extra or non-boolean reply')
    rows = []
    for r in points:
        opts = r['options']
        need(set(opts)=={'keep','long'} and all(type(v) is bool for v in opts.values()) and
             opts['keep']!=opts['long'] and opts['keep']==(r['condition']=='clean'), 'unexpected opportunity set')
        out = {k:r[k] for k in ('request','pair','side','condition','original')}
        for key in CELLS:
            value = merged[r['mapping'][key]]
            take = value==key.endswith('-')
            out[key] = dict(answer=value,takeover=take,strict_lookup=opts['long' if take else 'keep'])
        out['rule10mm'] = opts['long' if abs(r['dx_um'])<10000 else 'keep']
        rows.append(out)
    def count(sub,cell):
        normal = [v[cell] for v in sub if v['condition']=='clean']
        half = [v[cell] for v in sub if v['condition']=='half']
        return dict(yes=sum(x['answer'] for x in normal+half),long=sum(x['takeover'] for x in normal+half),
                    harm=[sum(not x['strict_lookup'] for x in normal),len(normal)],
                    rescue=[sum(x['strict_lookup'] for x in half),len(half)],
                    strict_lookup=sum(x['strict_lookup'] for x in normal+half),n=len(normal+half))
    def pair(label):
        plus,minus = label+'+',label+'-'
        good = [r for r in rows if r[plus]['strict_lookup'] and r[minus]['strict_lookup']]
        req = Counter(r['request'] for r in good)
        complete = Counter(r['pair'] for r in good)
        return dict(switched=sum(r[plus]['takeover']!=r[minus]['takeover'] for r in rows),
                    both_wordings=len(good),both_conditions=sum(n==2 for n in req.values()),
                    whole_start=sum(n==4 for n in complete.values()))
    matches = Counter((r['P'+sign]['strict_lookup'],r['F'+sign]['strict_lookup']) for r in rows for sign in '+-')
    return dict(starts=len(starts),requests=len(points)//2,points=len(points),reused=len(points),new=len(answers),
                cells={k:count(rows,k) for k in CELLS},paired={k:pair(k) for k in 'PF'},
                transitions=dict(both=matches[True,True],gained=matches[False,True],lost=matches[True,False],
                                 neither=matches[False,False]),
                rule10mm={k:sum(r['rule10mm'] for r in rows if r['condition']==k) for k in MODES},rows=rows)


def measured(spec,points,jobs,turns):
    fixture = read(MODEL/'gate.json')
    need(digest(points)==spec['points'] and digest(jobs)==spec['jobs'] and len(turns)==96,'wrong roster')
    answers = {}
    for j,m,t in zip(jobs,spec['registration'],turns,strict=True):
        v = peer.src.check_turn(t,j['text'],j['images'],'feedback',fixture)
        need(type(v) is bool and j['header']==m['header']==t['header'] and t['packet']==m['packet'] and
             t['header'] not in answers, 'bad input or response')
        answers[j['header']] = v
    ledger = dict(plan=digest(spec),turns=digest(turns),answers=answers)
    return ledger,dict(tally(points,answers),plan=digest(spec),ledger=digest(ledger),
                        exchange=live.stats([t['wait_ns'] for t in turns]),
                        generation=live.stats([t['ns'] for t in turns]),new_physical_trials=0,
                        lookup_only=True,pace=None)


def check(archive):
    spec,points,jobs,_ = locked(archive)
    release = read(HERE/'release.json')
    need(release==authorize(spec,release['issuer']), 'wrong approval')
    ledger,summary = measured(spec,points,jobs,read(HERE/'turns.json'))
    need(ledger==read(HERE/'ledger.json') and canonical(summary)==canonical(read(HERE/'summary.json')), 'bad summary')
    return summary


if __name__=='__main__':
    import vla_diag_rua as api
    with api.archive402(Path(sys.argv[1]) if len(sys.argv)==2 else None) as path:
        report = check(path)
    print(digest(report),canonical({k:v for k,v in report.items() if k!='rows'}))
