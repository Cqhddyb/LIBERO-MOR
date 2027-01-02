"""Verify fully crossed live slot choices and their realized 438 branches. Standard library only."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import fit501 as fit
from fit501 import HERE, ROOT, canonical, digest, need, read, save, sha, source, task, v
import audit438 as other

FIT = '68b067b5fd091149afe5ac3c683aae1c34ad54aa4e9a81c3fb449c5b02e47960'
PHASES = v.old.PHASES
FIELDS = ('setup_ns','wait_ns','camera_ns','control_ns','wall_ns')
EVENTS = [dict(start=0,limit=280,end=280,reason='completed',remaining=0,returned=True,can_act=False)]


def unpack(path):
    raw = gzip.decompress(path.read_bytes())
    doc = json.loads(raw)
    need(raw==(canonical(doc)+'\n').encode('ascii'),'archive not canonical')
    return doc


def sources():
    return {x.relative_to(ROOT).as_posix():source(x) for x in (Path(__file__),HERE/'physical501.py',
        HERE/'views501.py',HERE/'fit501.py',fit.WORKER,v.OLD/'audit438.py',v.OLD/'control438.py',Path(task.__file__))}


def keyset(j):
    return [j['key'],digest(['reset',j['key']]),digest(['replay',j['key']])]


def design():
    d = fit.locked()
    doc,rep = fit.check(d)
    need(rep['fit']==FIT and rep['training_gate'],'training admission failed')
    p,screen = v.eligible()
    refs,rows = {},[]
    for stage in PHASES:
        prev = unpack(v.OLD/(stage+'.json.gz'))
        need(digest(prev)==read(v.OLD/(stage+'.seal.json'))['evidence'],'wrong qualification')
        for g in prev['groups']:
            i = g['index']
            refs[i] = [g['units'][k]['motion'] for k in (0,2)]
            room,pair,side = task.STARTS[i]
            train = 'Y' if pair==v.NAMES[0] else 'X'
            for j in (0,1):
                q = task.generate(i,2*j)[0]
                for flag in ('BU' if (i+j)%2==0 else 'UB'):
                    model = train+flag
                    a = d['actors'][model]
                    token = fit.learner.requested(q['instruction'])
                    need(not any(token==r[0] for r in a['labels']) and
                         sum(token==r[1] for r in a['labels'])==(16 if flag=='B' else 0),'unmatched exposure')
                    weights = doc['models'][model]['sha256']
                    key = digest(['rgb-first-438-six-hybrid',q['request'],a['key']])
                    rows.append(dict(index=i,slot=j,first_sign=side//130,model=model,weights=weights,asset=a['key'],
                        request=q['request'],bddl=q['bddl'],screen=digest(screen[i]),front=screen[i]['rgb']['agentview'],key=key))
    need(len(set(k for j in rows for k in keyset(j)))==192 and len({j['request'] for j in rows})==32 and
         Counter(j['model'] for j in rows)==Counter({k:16 for k in fit.IDS}),'wrong live roster')
    return dict(fit=FIT,host=p['host'],parent=digest(p),sources=sources(),phases=PHASES,jobs=rows), (d,doc,refs)


def locked():
    p,data = design()
    need(canonical(p)==canonical(read(HERE/'plan.json')),'live design drift')
    return p,data


def jobs(p,phase):
    return [j for j in p['jobs'] if j['index'] in PHASES[phase]]


def release(p,data,phase):
    prior = None if phase=='pilot' else digest(checked(p,data,'pilot'))
    return dict(plan=digest(p),phase=phase,previous=prior,batch=digest(jobs(p,phase)))


def item(data,j,unit):
    d,training,refs = data
    i,target,actor = j['index'],j['slot'],j['model']
    q = task.generate(i,2*target)[0]
    word = fit.learner.requested(q['instruction'])
    labels = d['actors'][actor]['labels']
    fit.gram_row(unit['cross'])
    answer = fit.score(labels,training['gram'],unit['cross'],word)
    selected = int(answer['side']!=j['first_sign'])
    key = j['key']
    need(set(unit)=={'motion','screen','cross','answer','packet','grants','acks','elapsed','replayed','replay_ns'}
         and unit['screen']==j['screen'] and canonical(answer)==canonical(unit['answer']) and
         unit['packet']==digest([j['weights'],sha(q['instruction'].encode()),j['front']]) and
         canonical(unit['grants'])==canonical(EVENTS) and unit['acks']==digest([
             dict(start=t,end=t+1,remaining=279-t,writer='skill') for t in range(280)]),'wrong policy, action or grant')
    times = unit['elapsed']
    need(set(times)==set(FIELDS) and all(type(x) is int and 0<x<task.WALL_NS for x in times.values()) and
         sum(times[k] for k in FIELDS[:-1])<=times['wall_ns'] and type(unit['replay_ns']) is int and
         0<unit['replay_ns']<task.WALL_NS,'invalid timings')
    m = unit['motion']
    need(canonical(m)==canonical(dict(refs[i][selected],key=key)) and unit['replayed']==digest(m),
         'selected branch not reproduced by the receiver and independent replay')
    grades = [task.score(m['signals'],k) for k in (0,2)]
    need(canonical(grades)==canonical([other.judge(m['signals'],k) for k in (0,2)]),'inconsistent grades')
    ok,wrong = grades[target],grades[1-target]
    return dict(index=i,request=q['request'],target=word,room=q['room'],arm=actor[1],train=actor[0],
                selected=q['items'][selected],side=answer['side'],margin=answer['margin'],match=target==selected,
                gripped=bool(ok['grips']),strict=ok['strict'],tolerant=ok['tolerant'],nominal=ok['nominal20'],
                other_strict=wrong['strict'],regrasp=ok['regrasp'],lost=ok['lost_after_done'],
                actions=m['commands'],sim_us=m['sim_us'],replay_ns=unit['replay_ns'],**times)


def verify(p,data,phase,doc):
    t = release(p,data,phase)
    need(t==read(HERE/(phase+'.release.json')) and set(doc)=={'ticket','units'} and doc['ticket']==digest(t),
         'wrong batch authorization')
    items,cross = [],{}
    for j,u in zip(jobs(p,phase),doc['units'],strict=True):
        items.append(item(data,j,u))
        need(cross.setdefault(j['index'],u['cross'])==u['cross'],'different initial products')
    return dict(evidence=digest(doc),items=items)


def checked(p,data,phase):
    doc = unpack(HERE/(phase+'.json.gz'))
    rep = verify(p,data,phase,doc)
    need(read(HERE/(phase+'.seal.json'))==dict(report=digest(rep),evidence=digest(doc)),'changed live evidence')
    return rep


def tally(rows):
    starts = sorted({x['index'] for x in rows})
    need(all(len({x['request'] for x in rows if x['index']==i})==2 for i in starts) and
         len(rows)==2*len(starts),'not a complete instruction reversal')
    pairs = [[x for x in rows if x['index']==i] for i in starts]
    return dict(n=len(rows),starts=len(pairs),both_strict=sum(a['strict'] and b['strict'] for a,b in pairs),
        changed_side=sum(a['side']!=b['side'] for a,b in pairs),ties=sum(x['margin']==0 for x in rows),
        **{k:sum(x[k] for x in rows) for k in ('match','gripped','strict','tolerant','other_strict','nominal',
                                              'regrasp','lost','replay_ns','sim_us',*FIELDS)})


def card(rows):
    pair = {a:{x['request']:x for x in rows if x['arm']==a} for a in 'BU'}
    b,u = pair.values()
    need(b.keys()==u.keys() and len(b)*2==len(rows) and b,'not matched')
    result = dict(executions=len(rows),requests=len(b),starts=len(set(x['index'] for x in rows)),
                  different_tapes=len({x['actions'] for x in rows}),target_trained_live=None)
    for a,d in pair.items():
        result[a]=dict(all=tally(list(d.values())),**{k:{val:tally([x for x in d.values() if x[k]==val])
                       for val in sorted(set(x[k] for x in d.values()))} for k in ('room','train')})
    result['paired'] = {label:sum((b[k]['strict'],u[k]['strict'])==s for k in b) for label,s in
                        zip(('both','named_only','anonymous_only','neither'),[(1,1),(1,0),(0,1),(0,0)],strict=True)}
    return result


def collect(stages):
    p,data = locked()
    records = [checked(p,data,phase) for phase in stages]
    rows = [x for r in records for x in r['items']]
    return dict(reports=[digest(z) for z in records],card=card(rows),rows=rows)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pilot',action='store_true')
    cli.add_argument('--expect')
    cli.add_argument('--save',type=Path)
    args = cli.parse_args()
    rep = collect(['pilot'] if args.pilot else PHASES)
    if args.expect:
        need(digest(rep)==args.expect,'report checksum changed')
    if args.save:
        save(args.save,rep)
    print(canonical(rep['card']),digest(rep))
