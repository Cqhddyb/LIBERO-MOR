"""Independent recount of online visual return decisions, physics and replay evidence."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CONTROL = HERE.parent/'codex-391-rua-post-return-actuation'
SELECT = HERE.parent/'codex-393-rua-order-selector'
sys.path[:0] = [str(CONTROL),str(SELECT)]
import read391 as ref
import selector393 as choice
from read391 import PHASES, ROOT, task, base, path, need, pin, read, save, sha, encode, valid
from selector393 import peer, wire
import vla_diag_rua_visual_recovery as sdk

MODEL = '6878303de659f01f3a9d2df125f18199f49709b83d7916510339fed7f65af90a'
CONTROLS = {'dev':'f60f6bc3e429de050386fffd3c71ba5b355dc4eea9e5290965a3a01cc827258e',
            'confirm':'012b324c4f5b851feeec127ce0e654ff9dbd47b1f2b84a288cb73dede53d8d0b'}
MODES = ('autonomous','given')


@lru_cache(maxsize=1)
def sources():
    first = choice.verify('pilot')
    need(pin(first)==MODEL,'primary order choices changed')
    answers = {(c['index'],c['first']):r['turn'] for c,r in
               zip(choice.roster('pilot'),first['records'],strict=True)}
    data = ref.parent()
    control = {}
    for phase,i in PHASES.items():
        d = ref.verify(phase)
        need(pin(d)==CONTROLS[phase],'control panel drift')
        for job,r in zip(ref.permit(phase)['rows'],d['records'],strict=True):
            control[i,job['first'],job['arm']] = r
    fixtures = read(SELECT/'gate.json')
    need(peer.qualify(fixtures)==choice.ANCHOR,'wrong model protocol')
    return answers,data,control,fixtures


def arm(slot,fault,feedback):
    if fault is None:
        return ref.CLEAN
    return ('first','second')[slot]+('-servo' if feedback else '-play')


def text(j):
    raw = task.generate(j['index'],j['first'])[0]['instruction']
    return sdk.prompt(raw,j['tool'],j['slot'],j['flip'])


def schedule(i):
    answers,data,control,_ = sources()
    gaps = data[i]['screens'][0]['start']['gaps_um']
    jobs = []
    for j in (0,1):
        decided = answers[i,j]
        selected = choice.sdk.resolve(gaps,decided['value'])
        req = base.group(i)['requests'][j]
        for k in dict.fromkeys([selected,j]):
            modes = [name for name,idx in zip(MODES,(selected,j)) if k==idx]
            order = 'near' if gaps[k]>0 else 'far'
            original = data[i]['arms'][k]['motion']['commands']
            for slot,t in enumerate(path.RETURNS):
                flip = bool((i==31)^j^slot)
                pair = []
                for fault in ([t,None] if flip^k else [None,t]):
                    r = dict(index=i,first=j,selected=k,tool=order,original=original,modes=modes,request=req,
                             slot=slot,fault=fault,flip=flip,order_turn=pin(decided),at=t+path.LENGTH)
                    ctrl = control[i,k,arm(slot,fault,False)]
                    images = sdk.photos(ctrl['host']['photos'],slot)
                    need(images==sdk.photos(control[i,k,arm(slot,fault,True)]['host']['photos'],slot),
                         'nonidentical references at decision')
                    header = sha(wire.header(text(r),images))
                    r.update(header=header,images=images,key=pin([sdk.VERSION,choice.ANCHOR,req,order,header]))
                    pair.append(r)
                a,b = pair
                need(text(a)==text(b) and a['images'][:2]==b['images'][:2] and a['images'][2]!=b['images'][2],
                     'sham and outage not matched or imperceptible')
                jobs.extend(pair)
    return jobs


def plan():
    phases = {p:schedule(i) for p,i in PHASES.items()}
    all_jobs = sum(phases.values(),[])
    need([len(rows) for rows in phases.values()]==[12,12] and
         all(len({r[k] for r in all_jobs})==24 for k in ('key','header')), 'repeated input or run')
    paths = [Path(__file__),HERE/'run394.py',Path(sdk.__file__)]
    return dict(version=sdk.VERSION,prior=MODEL,selector=choice.lock(),controls=CONTROLS,transport=ref.lock(),
                gate=choice.ANCHOR,phases=phases,limit_ns=task.WALL_NS,ticks=task.TICKS,
                sources={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in paths})


def lock():
    obj = plan()
    need(encode(obj)==encode(read(HERE/'plan.json')),'plan changed')
    return pin(obj)


def permit(phase):
    return dict(plan=lock(),phase=phase,dev=pin(verify('dev')) if phase=='confirm' else None,
                jobs=schedule(PHASES[phase]))


def approved(phase):
    p = permit(phase)
    need(encode(p)==encode(read(HERE/(phase+'.release.json'))),'batch not approved')
    return p


def recount(record,job):
    answers,data,controls,fixtures = sources()
    i,j,k,slot,fault = (job[s] for s in ('index','first','selected','slot','fault'))
    turn = record['turn']
    r = {name:v for name,v in record.items() if name!='turn'}
    v = peer.check_turn(turn,text(job),job['images'],'feedback',fixtures)
    meta,w = r['host'],r['wire']
    name = arm(slot,fault,v)
    actual = ref.recount(r,dict(job,first=k,arm=name),data[i])
    target = controls[i,k,name]
    need(encode(r['motion'])==encode(dict(target['motion'],key=job['key'])) and
         meta['photos']==target['host']['photos'] and w['segments']==target['wire']['segments'] and
         r['state_blocks']==target['state_blocks'] and sdk.photos(meta['photos'],slot)==job['images'],
         'applied trajectory, decision prefix or camera mismatch')
    need(turn['header']==job['header'] and turn['wait_ns']+meta['camera_ns']<=meta['wall_ns'] and
         turn['wait_ns']<=meta['physical_ns'], 'camera or decision off the wall clock')
    expected = job['at'] if v and fault is not None else None
    need(w['first_request_change']==w['first_write_change_after']==expected and
         w['changed']==([] if fault is None else list(range(fault,job['at']))),'premature intervention or bad outage')
    gaps = data[i]['screens'][j]['start']['gaps_um']
    def mark(row):
        return task.score(row['motion']['signals'],gaps,j)
    scored = mark(r)
    play,servo = [mark(controls[i,k,arm(slot,fault,b)])['strict'] for b in (False,True)]
    need(scored['strict']==(servo if v else play),'recount does not match selected branch')
    return dict(key=job['key'],index=i,first=j,selected=k,slot=slot,tool=job['tool'],modes=job['modes'],
                outage=fault is not None,feedback=v,first_listed=v!=job['flip'],order_ok=j==k,
                original_wait_ns=answers[i,j]['wait_ns'],wait_ns=turn['wait_ns'],generate_ns=turn['ns'],
                wall_ns=meta['wall_ns'],camera_ns=meta['camera_ns'],as_selected=actual['score']['strict'],
                playback=play,servo=servo,first_change=expected,**{key:scored[key] for key in
                ('strict','premature','ordered','lost_first','nominal20','relation20','released20','low_impact')})


def metrics(rows):
    pairs = {}
    for r in rows:
        group = pairs.setdefault((r['index'],r['first'],r['slot']),{})
        need(r['outage'] not in group,'duplicate question')
        group[r['outage']] = r
    labels = Counter()
    for pair in pairs.values():
        need(set(pair)=={False,True},'unmatched pair')
        a,b = (pair[k]['feedback'] for k in (False,True))
        labels[('always_on' if b else 'inverted') if a else ('both_correct' if b else 'always_off')] += 1
    def count(fault):
        group = [r for r in rows if r['outage']==fault]
        counts = {k:sum(r[k] for r in group) for k in ('feedback','first_listed','strict','as_selected',
                  'order_ok','nominal20','relation20','released20','ordered','premature','lost_first',
                  'low_impact','playback','servo')}
        return dict(n=len(group),**counts,rescuable=sum(not r['playback'] and r['servo'] for r in group),
                    rescued=sum(not r['playback'] and r['strict'] for r in group),
                    harmed=sum(r['playback'] and not r['strict'] for r in group),
                    missed=sum(not r['feedback'] for r in group) if fault else None,
                    false_trigger=counts['feedback'] if not fault else None)
    return dict(sham=count(False),outage=count(True),pairs=dict(n=len(pairs),**{k:labels[k] for k in
                ('both_correct','inverted','always_on','always_off')}))


def summarize(records,jobs):
    need(type(records) is list and len(records)==len(jobs)==len({r['turn']['packet'] for r in records}),
         'incomplete or repeated calls')
    rows = [recount(r,j) for r,j in zip(records,jobs,strict=True)]
    groups = {m:[r for r in rows if m in r['modes']] for m in MODES}
    key = lambda r:(r['index'],r['first'],r['slot'],r['outage'])
    # Sham/outage presentation is counterbalanced by selected order, not aligned by row.
    paired = list(zip(*(sorted(groups[m],key=key) for m in MODES),strict=True))
    need(all(key(a)==key(b) and b['order_ok'] and (a['key']==b['key'])==a['order_ok'] for a,b in paired),
         'wrong matched order controls')
    gap = {name:dict(Counter(('both' if b['strict'] else 'lost') if a['strict'] else
                             ('gained' if b['strict'] else 'neither') for a,b in paired if a['outage']==flag))
           for name,flag in [('sham',False),('outage',True)]}
    clocks = {k:choice.stats([r[k] for r in rows]) for k in ('generate_ns','wait_ns','camera_ns','wall_ns')}
    return dict(physical=len(rows),shared=sum(len(r['modes'])==2 for r in rows),returns=2*len(rows),
                reads=sum(r['host']['reads'] for r in records),captures=sum(r['host']['captures'] for r in records),
                modes={m:metrics(group) for m,group in groups.items()},order_comparison=gap,
                by_stage={m:[metrics([r for r in group if r['slot']==s]) for s in (0,1)] for m,group in groups.items()},
                clocks=clocks,rows=rows,records=pin(records))


def verify(phase):
    p = approved(phase)
    d = read(HERE/(phase+'.json.gz'))
    need(set(d)=={'release','records','summary'} and d['release']==pin(p) and
         encode(d['summary'])==encode(summarize(d['records'],p['jobs'])),'changed evidence')
    return d


def combine():
    docs = [verify(p) for p in PHASES]
    records = [r for d in docs for r in d['records']]
    return dict(inputs=list(map(pin,docs)),summary=summarize(records,sum(plan()['phases'].values(),[])))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    for k in ('freeze','combine','check'):
        mode.add_argument('--'+k,action='store_true')
    for k in ('release','verify'):
        mode.add_argument('--'+k,choices=PHASES)
    a = cli.parse_args()
    if a.freeze:
        save(HERE/'plan.json',plan())
        print('plan',lock())
    elif a.release:
        save(HERE/(a.release+'.release.json'),permit(a.release))
        print('release',pin(approved(a.release)))
    else:
        result = verify(a.verify) if a.verify else combine()
        if a.combine:
            save(HERE/'card.json',result)
        if not a.verify:
            need(encode(result)==encode(read(HERE/'card.json')),'card drift')
        print('verified',pin(result),result['summary']['physical'],result['summary']['modes'])
