"""Commit unique worker inputs and cross explicit object reports with paired tool selections."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-219-rua-rebuild-interrupt'))
import card219 as prior
from card219 import bank,source,pin,read,save,api,encode,need
from vla_diag_rua_push_panel import wire,sha
import infer220 as worker
from infer220 import MODELS
import serve8_220 as fixed

INTERRUPTION = '3a4182a8efdd6a99ba0378a4fd307b75c6992d7adcd20b42560c2860284769f8'
PILOT = '24912d23fb53b8801161da64304fdca2c65bc38e0d853032534a8da1b86681d1'
REST = '6d6b618f8dc941a5f971b0ad100c94e8b5468d0d32c31018dd19fc3d29039b0f'
VERSION = 'rua-identify-or-act-v1'


@lru_cache(None)
def schedule():
    verified = prior.published()
    existing = bank.observed()
    questions = {}
    for j,record in enumerate(verified['records']):
        a,b = record['inputs']
        v = a['views']
        need(v==b['views'] and record['trial']['index']==j,'misaligned images')
        for want in (-1,0,1):
            text = worker.ASK if want==-1 else bank.panel.question(want)
            key = api.identity(text,v)
            need(key not in questions,'duplicate input')
            if want!=-1:
                need(existing[j,want]['question']==key,'old payload not matched')
            questions[key] = dict(pair=j,kind=want,text=text,views=v)
    spec = dict(schema=VERSION,bank=pin(verified),workers={m:worker.profile(m) for m in MODELS})
    for part in ('pilot','rest'):
        ids = sorted((k for k,q in questions.items() if (q['pair']<8)==(part=='pilot')),key=lambda k:pin([VERSION,k]))
        spec[part] = {'2b':[k for k in ids if questions[k]['kind']==-1],'8b':ids}
    need(len(questions)==192 and [len(spec[p][m]) for p in ('pilot','rest') for m in MODELS]==[8,24,56,168],
         'unexpected denominator')
    return spec,questions


def payload(q,archive):
    raw = (archive/f"{q['pair']}.rgb").read_bytes()
    images = bank.pair(raw)
    need(list(map(sha,images))==q['views'],'different raw views')
    return wire.payload(q['text'],raw)[:-1]


def packets(questions,archive):
    digests = {}
    for key,q in questions.items():
        data = payload(q,archive)
        stage,k,text,views = worker.unpack(data)
        need(k==key and stage==(2 if q['kind']==-1 else 3) and text==q['text'] and
             [sha(im.tobytes()) for im in views]==q['views'],'worker framing')
        digests[key] = sha(data)
    return digests


@lru_cache(None)
def frozen():
    plan,qs = schedule()
    d = read(HERE/'plan.json')
    need(set(d)=={'plan','packets'} and encode(plan)==encode(d['plan']) and set(d['packets'])==set(qs)
         and len(set(d['packets'].values()))==192,'roster drift')
    for k,q in qs.items():
        source.ref.old.digest(d['packets'][k])
        if q['kind']!=-1:
            need(bank.observed()[q['pair'],q['kind']]['packet']==d['packets'][k],'different selection request')
    return d,qs


def interruption():
    doc = read(HERE/'interruption.json',INTERRUPTION)
    spec,qs = frozen()
    k = spec['plan']['pilot']['8b'][0]
    old = doc['stopped8']
    need(old['calls']==0 and old['log']==sha(b'') and old['failure']=='pre-decode-stage-3-rejected'
         and old['reservation']==dict(question=k,packet=spec['packets'][k])
         and (qs[k]['pair'],qs[k]['kind'])==(2,1),'unexpected interruption')
    return doc


def keys_for(model,part):
    keys = frozen()[0]['plan'][part][model]
    if (model,part)==('8b','pilot'):
        need(keys[0]==interruption()['stopped8']['reservation']['question'],'wrong quarantine')
        return keys[1:]
    return keys


def continuation():
    spec,_ = frozen()
    return dict(plan=pin(spec),interruption=INTERRUPTION,profile8=fixed.profile(),
                remaining8=keys_for('8b','pilot'),rest=spec['plan']['rest'])


def checked_continuation():
    doc = read(HERE/'continuation.json')
    need(encode(doc)==encode(continuation()),'changed recovery contract')
    return doc


def dispatch(model,part,archive,out,argv,timeout=240):
    spec,qs = frozen()
    need(part in ('pilot','rest') and model in MODELS,'bad group')
    checked_continuation()
    need((model,part)!=('2b','pilot') and not (HERE/(part+'.json')).exists(),'already sealed')
    if part=='rest':
        need(PILOT is not None,'unaccepted pilot')
        pilot(read(HERE/'pilot.json',PILOT))
    keys = keys_for(model,part)
    need(packets(qs,archive)==spec['packets'],'raw packet mismatch')
    out.mkdir(parents=True)
    items = []
    with wire.worker(argv,timeout) as exchange:
        for j,k in enumerate(keys):
            data = payload(qs[k],archive)
            receipt = dict(question=k,packet=sha(data))
            need(receipt['packet']==spec['packets'][k],'changed just before dispatch')
            save(out/(k+'.sent'),receipt)
            start = time.perf_counter_ns()
            answer = wire.parse_reply(exchange(data+b'\n'),k)
            result = dict(**receipt,answer=answer,wait_ns=time.perf_counter_ns()-start)
            save(out/f'{j:03d}.json',result)
            items.append(result)
            if (j+1)%8==0:
                print(model,part,j+1,len(keys),flush=True)
    save(out/'answers.json',items)


def verify_gate(gate,profile):
    need(set(gate)=={'profile','checks'} and encode(gate['profile'])==encode(profile) and
         len(gate['checks'])==2,'wrong checkpoint')
    warm = worker.small.synthetic()
    stage,key,text,_ = worker.unpack(warm)
    for r in gate['checks']:
        need(r['answer'] in (*worker.small.WORDS[0],'INVALID'),'bad warmup')
        source.validate_call(r,stage,key,text,sha(warm),r['answer'])
    stable = [pin({k:v for k,v in r.items() if k!='local_ns'}) for r in gate['checks']]
    need(stable[0]==stable[1],'unstable synthetic check')
    return stable[0]


def verify(m,part,d):
    spec,qs = frozen()
    profile = spec['plan']['workers'][m] if m=='2b' else checked_continuation()['profile8']
    keys = keys_for(m,part)
    need(set(d)=={'plan','gate','calls','rows'} and d['plan']==pin(spec) and type(d['calls']) is list and
         type(d['rows']) is list and len(d['calls'])==len(d['rows'])==len(keys),'missing or extraneous replies')
    stable = verify_gate(d['gate'],profile)
    if m=='8b':
        old = interruption()['stopped8']
        need(verify_gate(old['gate'],spec['plan']['workers'][m])==stable,'changed calibration after recovery')
    for k,h,c in zip(keys,d['rows'],d['calls'],strict=True):
        q = qs[k]
        identify = q['kind']==-1
        menu = worker.NAMES if identify else worker.ACTS
        need(set(h)=={'question','packet','answer','wait_ns'} and h['question']==k and
             h['packet']==spec['packets'][k] and type(h['wait_ns']) is int and h['wait_ns']>0 and
             h['answer'] in (*menu,'INVALID'),'mismatched response')
        source.validate_call(c,2 if identify else 3,k,q['text'],h['packet'],h['answer'])
        need(c['local_ns']<=h['wait_ns'],'inconsistent timing')
    return stable


def seal(m,part,out,archive):
    spec,qs = frozen()
    ids = keys_for(m,part)
    need(packets(qs,archive)==spec['packets'] and {p.stem for p in out.glob('*.sent')}==set(ids),'missing input')
    rows = read(out/'answers.json')
    for j,(k,r) in enumerate(zip(ids,rows,strict=True)):
        need(read(out/(k+'.sent'))==dict(question=k,packet=spec['packets'][k]) and
             encode(read(out/f'{j:03d}.json'))==encode(r),'missing host record')
    raw = (out/'calls.jsonl').read_bytes()
    calls = [json.loads(x) for x in raw.splitlines()]
    need(b''.join(encode(r)+b'\n' for r in calls)==raw,'damaged worker log')
    item = dict(plan=pin(spec),gate=read(out/'gate.json'),calls=calls,rows=rows)
    verify(m,part,item)
    return item


def pilot(data):
    need(set(data)==set(MODELS),'incomplete pilot')
    need(encode(data['2b'])==encode(interruption()['sealed2']),'replaced completed pilot')
    return {m:verify(m,'pilot',data[m]) for m in MODELS}


def archived():
    rows = {}
    for part in ('pilot','rest'):
        for row in read(source.HERE/f'live-{part}.json.gz')['rows']:
            h = row['host']
            need(h['question'] not in rows,'duplicate archive')
            rows[h['question']] = h['answer']
    need(set(rows)=={k for k,q in schedule()[1].items() if q['kind']>=0},'old action scope')
    return rows


def joint(groups):
    def tally(cells):
        out = dict(n=len(cells),both=0,report_only=0,actions_only=0,neither=0)
        for cell in cells:
            yes = all(r['identify'] for r in cell)
            act = all(r['match'] for r in cell)
            out[('neither','actions_only','report_only','both')[2*int(yes)+int(act)]]+=1
        return out
    return {field:tally([g for g in groups if all(r[field] for r in g)]) for field in ('all','contact','opportunity')}


def panel(values,gap=None):
    """No imputation. Identify a single missing action by its exact key, never by the score."""
    _,qs = schedule()
    need(gap is None or (gap in qs and qs[gap]['kind']>=0),'only a specified action can be missing')
    need(set(values)==set(qs)-({gap} if gap else set()),'wrong input set')
    grid = {(q['pair'],q['kind']):values.get(k) for k,q in qs.items()}
    rows,actions = [],[]
    for j,r in enumerate(source.references()[1]['rows']):
        obj = r['goal']//2
        label = grid[j,-1]
        need(label in (*worker.NAMES,'INVALID'),'output vocabulary mismatch')
        current = []
        for w in (0,1):
            reply = grid[j,w]
            expected = bank.panel.intent(r['goal'],w)
            need(reply in (*worker.ACTS,'INVALID',None),'output vocabulary mismatch')
            current.append(dict(expected=expected,answer=reply,correct=reply==expected))
        actions.extend(current)
        rows.append(dict(all=True,contact=r['contact'],opportunity=r['opportunity'],
                         identify=label==worker.NAMES[obj],answer=label,truth=worker.NAMES[obj],
                         complete=all(a['answer'] is not None for a in current),
                         match=all(a['correct'] for a in current),
                         possible=all(a['answer'] is None or a['correct'] for a in current)))
    need(sum(a['answer'] is None for a in actions)==int(gap is not None),'missing value inside a receipt')
    singles = [[r] for r in rows]
    pairs = [[rows[4*i+d],rows[4*i+2+d]] for i in range(16) for d in range(2)]
    mirrors = [pairs[4*i+d]+pairs[4*i+2+d] for i in range(8) for d in range(2)]
    return rows,actions,dict(per_prefix=singles,paired=pairs,mirrored=mirrors)


def bounded(groups):
    """Only complete groups enter the four cells. Bounds are for all assigned groups."""
    result = joint([g for g in groups if all(r['complete'] for r in g)])
    for field,table in result.items():
        eligible = [g for g in groups if all(r[field] for r in g)]
        def interval(report):
            return [sum(all(r[k] and (r['identify'] or not report) for r in g) for g in eligible)
                    for k in ('match','possible')]
        table.update(planned=len(eligible),incomplete=len(eligible)-table['n'],
                     reports=sum(all(r['identify'] for r in g) for g in eligible),
                     both_bounds=interval(True),actions_bounds=interval(False))
    return result


def observed(actions):
    replies = [a for a in actions if a['answer'] is not None]
    count = sum(a['correct'] for a in replies)
    missing = len(actions)-len(replies)
    return dict(planned=len(actions),received=len(replies),missing=missing,correct=count,
                correct_bounds=[count,count+missing],
                choices={k:sum(a['answer']==k for a in replies) for k in (*worker.ACTS,'INVALID')})


def summarize(values,gap=None):
    rows,actions,groups = panel(values,gap)
    confusion = {t:{k:sum(r['truth']==t and r['answer']==k for r in rows) for k in (*worker.NAMES,'INVALID')}
                 for t in worker.NAMES}
    return dict(name_confusion=confusion,name_correct=sum(r['identify'] for r in rows),
                decisions=observed(actions),by_intent={k:observed([a for a in actions if a['expected']==k])
                for k in worker.ACTS},**{k:bounded(v) for k,v in groups.items()})


def recount(first,rest):
    expected = pilot(first)
    need(set(rest)==set(MODELS),'incomplete remainder')
    cards = {}
    for m in MODELS:
        need(verify(m,'rest',rest[m])==expected[m],'worker changed')
        values = archived() if m=='2b' else {}
        for row in first[m]['rows']+rest[m]['rows']:
            need(row['question'] not in values,'repeated call')
            values[row['question']] = row['answer']
        gap = interruption()['stopped8']['reservation']['question']
        cards[m] = summarize(values,gap if m=='8b' else None)
        # Same complete groups for both models. Mask only for this additional comparison.
        shared = summarize({k:v for k,v in values.items() if k!=gap},gap)
        cards[m]['common'] = {key:{field:{k:t[k] for k in ('n','both','report_only','actions_only','neither')}
                                  for field,t in shared[key].items()} for key in ('per_prefix','paired','mirrored')}
    n = sum(len(b[m]['calls']) for b in (first,rest) for m in MODELS)
    need(n==255,'wrong number of actual responses')
    return dict(plan=pin(frozen()[0]),continuation=pin(checked_continuation()),receipts=pin([first,rest]),
                new_planned=256,new_calls=n,pre_decode_rejection=gap,archive_2b=128,
                new_physical=0,synthetic=20,cards=cards)


def check():
    return recount(read(HERE/'pilot.json',PILOT),read(HERE/'rest.json',REST))


def display(card):
    for m,c in card['cards'].items():
        print('220 |',m,'| offline name /64',c['name_correct'],'| actions',c['decisions'],
              '| same complete pairs',c['common']['paired']['all'],'| all 32 both bounds',c['paired']['all']['both_bounds'])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--freeze':
        spec,questions = schedule()
        save(HERE/'plan.json',dict(plan=spec,packets=packets(questions,Path(sys.argv[2]))))
        print(pin(frozen()[0]))
    else:
        need(len(sys.argv)==1,'unexpected arguments')
        doc = check()
        print(pin(doc))
        display(doc)
