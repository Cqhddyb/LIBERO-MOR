"""Freeze only prefixes and questions. Never include the four-arm outcome bank in a worker."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import vla_diag_rua_live_split as api
from vla_diag_rua_live_split import need, pin, wire, h

CONTROL = pin([api.VERSION,'synthetic-only','FF-FT-TF-TT'])
WEIGHTS = '611e97f3f5c029ccc5f7d99bc6a74f27abfaf90c8875956e186d53defbd0d44e'
PEER = pin([api.VERSION,WEIGHTS,'bf16-sdpa','exact-next-token',api.VALUES])
PARENT = 'b92c61ef2a1976fc96001f678653f2873973d2f25b1c9be90f79d0d22e365508'


def build(tickets,observations):
    need(pin(tickets)==PARENT and len(observations)==300,'changed source roster')
    requests = []
    for j,(t,v) in enumerate(zip(tickets[::4],observations,strict=True)):
        need(t['branch']==h.base.GOALS[j%2] and t['capture']==v['capture'] and v['tick']==280 and
             t['handback']==v['after_first']==v['after_second']==v['before'] and v['rgb']==v['repeat'] and
             v['rgb'][0]!=v['rgb'][1] and (t['slot']<4)==(j<8),'wrong hand-back')
        labels = ['black bowl' if obj=='akita_black_bowl' else obj.replace('_',' ')
                  for obj in t['scene'].split('--')[2:]]
        for goal in h.base.GOALS:
            user = h.instruction(labels,goal)
            messages = [api.prompt(user,f) for f in api.FIELDS]
            requests.append(dict(index=2*j+h.base.GOALS.index(goal),slot=t['slot'],goal=goal,initial=t['branch'],
                objects=labels,reset=t['reset'],prefix=t['source']['prefix'],handback=t['handback'],rgb=v['rgb'],
                prompts=[h.sha(s.encode()) for s in messages],question=h.question(messages[0],v['rgb'])))
    need(len({q['question'] for q in requests})==len(requests)==600 and
         len({(q['slot'],q['initial'],q['goal']) for q in requests})==600,'duplicate first decision')
    for i in range(0,600,4):
        group = requests[i:i+4]
        need(len({(q['slot'],q['reset'],tuple(q['objects'])) for q in group})==1 and
             all(a['prompts']==b['prompts'] and a['rgb']!=b['rgb'] for a,b in zip(group[:2],group[2:])),
             'unmatched branch')
    return requests


def registration(q,profile,state):
    need(profile in (CONTROL,PEER) and h.valid(state),'unregistered start')
    session = pin([api.VERSION,profile,q])
    return dict(session=session,profile=profile,state=state,chain=pin(['chain',session]),objects=list(q['objects']),
                goal=q['goal'],initial=q['initial'])


def synthetic(i):
    need(type(i) is int and 0<=i<16,'outside synthetic control')
    return [api.VALUES[i//8],api.VALUES[(i//4)%2]]


@lru_cache(None)
def public():
    sys.path.insert(0,str(SHARED/'codex-293-rua-split-repair'))
    import audit293 as a
    import seal293 as s
    rows = a.load(a.HERE/'pilot.json.gz',a.PILOT)+a.load(a.HERE/'rest.json.gz',s.REST)
    views = [v['views'][1] for k,phase in enumerate(a.PHASES)
             for v in a.load(SHARED/'codex-289-rua-handback-frames'/(phase+'.json.gz'),a.VIEWS[k])]
    return build([r['ticket'] for r in rows],views)


def previous():
    sys.path.insert(0,str(SHARED/'codex-296-rua-explicit-recovery'))
    import exam296 as e
    panels = [x for f in (e.e,e.exam287,e) for x,_ in f.panels().values()]
    panels.extend([e.exam292.plan(),*(e.exam.plan(phase) for phase in e.PHASES)])
    questions = {x['key'] for p in panels for x in p['requests']}
    prompts = {h.sha(x['text'].encode()) for p in panels for x in p['requests']}
    rows = public()
    need(not any(q['question'] in questions or set(q['prompts']) & prompts for q in rows),'reissued question')
    return len(questions),len(prompts)


def verify(q,profile,row):
    reg,receipt = row['registration'],row['receipt']
    i = q['index']
    need(row['index']==i and pin(reg)==pin(registration(q,profile,reg['state'])) and
         api.verify(reg,receipt) and type(row['elapsed_ns']) is type(row['reset_ns']) is int and
         row['reset_ns']>0 and row['elapsed_ns']>=row['reset_ns']+receipt['wall_ns']+receipt['judge_ns'],
         'unbound clocks or registration')
    decisions = receipt['decisions']
    need(receipt['returns'][0]['end']['state']==q['handback'] and decisions[0]['rgb']==q['rgb'] and
         decisions[0]['question']==q['question'] and row['replay']==dict(physical=row['physical'],
         ticks=280*len(receipt['returns']),images=[d['packet'] for d in decisions]),'invalid replay')
    for d in decisions:
        line = wire.encode(dict(answer=d['value'],question=d['question']))+b'\n'
        need(h.sha(line)==d['reply'],'reply commitment')
    if profile==CONTROL:
        need([d['value'] for d in decisions]==synthetic(i),'wrong control schedule')


if __name__=='__main__':
    rows = public()
    print('roster',pin(rows),'control',CONTROL,'model',PEER)
    if sys.argv[1:]==['compare']:
        print('previous',previous())
