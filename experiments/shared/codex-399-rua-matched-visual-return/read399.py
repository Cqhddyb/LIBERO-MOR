"""Match a second live supervisor on the original visual return inputs, not by row order."""
import argparse
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SELECT = HERE.parent/'codex-397-rua-menu-8b'
BASELINE = HERE.parent/'codex-394-rua-visual-return'
sys.path[:0] = [str(SELECT),str(BASELINE)]
import read397 as menu
import read394 as previous
from read394 import (ref, choice, PHASES, ROOT, task, base, path, need, pin, read, save, sha, encode, valid,
                     peer, wire, sdk, MODES, metrics, text, arm, CONTROLS)

MODEL = '6e46664289c80981367dedf91b654ef0491941f8df1ab65985de2a3e2f6de7ab'
OLD = '8292045dd97f200fd8299e49736f3f770dff7754f3311d41715b704060292a47'
GATE = menu.GATE


@lru_cache(maxsize=1)
def sources():
    need(pin(menu.verify()) == MODEL and menu.peer.gate() == GATE, 'unverified 8B or original orders')
    answers = {(c['index'],c['first']):t for c,t in zip(menu.inputs()[0],read(SELECT/'turns.json'),strict=True)
               if c['index'] in PHASES.values() and not c['reverse']}
    need(len(answers) == 4 and all(t['value'] in ('near','far') for t in answers.values()), 'missing decisions')
    _, data, controls, _ = previous.sources()
    return answers, data, controls, read(SELECT/'gate.json')


@lru_cache(maxsize=1)
def counterpart():
    # Verify the existing 2B evidence, never reissue old prompts or actions.
    docs = [previous.verify(p) for p in PHASES]
    records = [r for doc in docs for r in doc['records']]
    summary = previous.summarize(records, sum(previous.plan()['phases'].values(), []))
    card = dict(inputs=list(map(pin, docs)), summary=summary)
    need(pin(card) == OLD and encode(card) == encode(read(BASELINE/'card.json')), 'changed 2B evidence')
    return summary['rows'], records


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
                    r.update(header=header,images=images,key=pin([sdk.VERSION,GATE,req,order,header]))
                    pair.append(r)
                a,b = pair
                need(text(a)==text(b) and a['images'][:2]==b['images'][:2] and a['images'][2]!=b['images'][2],
                     'sham and outage not matched or imperceptible')
                jobs.extend(pair)
    return jobs


def plan():
    phases = {p:schedule(i) for p,i in PHASES.items()}
    jobs = sum(phases.values(),[])
    old_rows, old_records = counterpart()
    old_keys = {r['key'] for r in old_rows}
    old_headers = {r['turn']['header'] for r in old_records}
    need([len(rows) for rows in phases.values()] == [12,8] and
         all(len({j[k] for j in jobs}) == len(jobs) for k in ('key','header')) and
         all(j['key'] not in old_keys and (j['header'] in old_headers or 'given' not in j['modes']) for j in jobs),
         'wrong overlap, key reuse or unmatched controls')
    files = [Path(__file__), HERE/'run399.py', Path(sdk.__file__), Path(menu.__file__)]
    return dict(version=sdk.VERSION, prior=MODEL, selector=menu.lock(), controls=CONTROLS, transport=ref.lock(),
                gate=GATE, baseline=OLD, phases=phases, limit_ns=task.WALL_NS, ticks=task.TICKS,
                sources={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in files})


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


def indexed(rows, records, mode):
    cells = {}
    for r,doc in zip(rows,records,strict=True):
        if mode not in r['modes']:
            continue
        cell = (r['index'], r['first'], r['slot'], r['outage'])
        need(r['key'] == doc['key'] and cell not in cells, 'wrong key or duplicate cell')
        cells[cell] = (r, doc['turn']['packet'])
    return cells


def match(rows, records, mode):
    """Condition on equal actual packets, not just equal task names or answer strings."""
    old = indexed(*counterpart(), mode)
    new = indexed(rows, records, mode)
    starts = {r['index'] for r in rows}
    expected = {k for k in old if k[0] in starts}
    need(set(new) == expected and len(expected) == 8*len(starts) > 0, 'missing matched condition')
    result = {}
    for flag,kind in [(False,'sham'), (True,'outage')]:
        same, full = [], []
        for k in sorted(new):
            if k[-1] != flag:
                continue
            (a,x), (b,y) = old[k], new[k]
            need((a['selected'] == b['selected']) == (x == y) and (mode != 'given' or x == y),
                 'same skill requires the exact same packet')
            full.append((a,b))
            if x == y:
                need((a['playback'],a['servo']) == (b['playback'],b['servo']), 'changed physical controls')
                same.append((a,b))
        def cross(pairs, f):
            return menu.paired_bool({i:f(a) for i,(a,b) in enumerate(pairs)},
                                    {i:f(b) for i,(a,b) in enumerate(pairs)})
        changed = [(a,b) for a,b in same if not a['playback'] and a['servo']]
        possible_harm = [(a,b) for a,b in same if a['playback']]
        result[kind] = dict(conditions=len(full), matching_packets=len(same),
                            strict_by_condition=cross(full,lambda r:r['strict']),
                            feedback_same=cross(same,lambda r:r['feedback']),
                            rescued_same=cross(changed,lambda r:r['strict']),
                            harmed_same=cross(possible_harm,lambda r:not r['strict']))
    return result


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
                clocks=clocks,rows=rows,records=pin(records),
                matched={m:match(rows, records, m) for m in MODES})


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
