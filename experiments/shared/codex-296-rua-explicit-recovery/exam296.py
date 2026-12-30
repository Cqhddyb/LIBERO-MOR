"""Fresh commands for the same physical hand-backs. No calls are made by this file."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-295-rua-report-to-repair'),
                str(HERE.parent/'codex-287-rua-view-control'),str(HERE.parent/'codex-292-rua-feedback-controls')]
from audit295 import controls,physical,exam,frames,e,pin,dump,read,require
from exam290 import PEERS,SOURCES,reference,sha
import exam287
import exam292
import vla_diag_rua_explicit_recovery as h
from seal293 import CARD,REST

PHASES = ('dev','transfer')
VIEWS = ('fresh','reset')


def protocol():
    return dict(schema=h.SCHEMA,mode='four-measured-branches',peers=PEERS,menus=h.MENUS,views=VIEWS,
                source=pin(exam.protocol()),order=frames.PLAN,physical=CARD,ledger=REST,
                scripts={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in
                         (Path(__file__),Path(h.__file__),Path(h.judge.__file__),Path(h.base.__file__))})


def design(items):
    unique,lookup = {},{}
    require(len(items)>0 and len(items)%2==0,'incomplete hand-back set')
    for i in range(0,len(items),2):
        pair = items[i:i+2]
        a,b = (r for r,_,_ in pair)
        # Reset tickets are per user intent. Pixels, not file IDs, match across the two goals.
        require(a['keys'][1]!=b['keys'][1] and (a['goal'],b['goal'])==h.base.GOALS and a['instruction']!=b['instruction'] and
                all(a[k]==b[k] for k in ('scene','slot','order','rgb')),'wrong hand-back pair')
        for r,_,_ in pair:
            for rotation in range(4):
                text = h.prompt(r['instruction'],rotation)
                for t,obs,_ in pair:
                    now = obs['views'][1]
                    require(now['tick']==280 and now['before']==now['after_first']==now['after_second'],
                            'unmatched moment')
                    for view,images,src in [('fresh',now['rgb'],[0,now['capture']]),
                                            ('reset',r['rgb'][1],[1,r['keys'][1]])]:
                        key = h.question(text,images)
                        query = dict(key=key,text=text,images=images,source=src)
                        require(images[0]!=images[1] and key==exam.api.v.question(text,images) and
                                unique.setdefault(key,query)==query,'ambiguous image binding')
                        ref = r['slot'],r['goal'],t['goal'],rotation,view
                        require(ref not in lookup,'repeated source intent')
                        lookup[ref] = key
    require(len(unique)==12*len(items) and len(lookup)==16*len(items),'wrong number of views')
    return list(unique.values()),lookup


@lru_cache(None)
def panels():
    known = {q['key'] for q in exam292.plan()['requests']}
    for source in (e.panels(),exam287.panels()):
        for plan,_ in source.values():
            known.update(q['key'] for q in plan['requests'])
    for phase in PHASES:
        known.update(q['key'] for q in exam.plan(phase)['requests'])
    result = {}
    for phase,count in zip(PHASES,(96,3504),strict=True):
        report,items = frames.panel(phase)
        requests,mapping = design(items)
        keys = {q['key'] for q in requests}
        require(len(requests)==len(keys)==count and not keys&known,'missing or previously issued question')
        known.update(keys)
        spec = dict(phase=phase,protocol=pin(protocol()),roster=report['receipts'],requests=requests)
        result[phase] = spec,mapping
    return result


def plan(phase):
    return panels()[phase][0]


def verify(peer,doc,spec):
    require(peer in PEERS and spec['protocol']==pin(protocol()) and pin(spec)==pin(plan(spec['phase'])) and
            set(doc)=={'gate','phase','protocol','plan','calls','host'} and doc['phase']==spec['phase'] and
            doc['plan']==pin(spec) and doc['protocol']==spec['protocol'],'wrong registration')
    exam.gate(peer,doc['gate'],reference(peer))
    answers = {}
    for q,call,host in zip(spec['requests'],doc['calls'],doc['host'],strict=True):
        key = q['key']
        e.prior.host.call(call,key,q['text'])
        require(key not in answers and key==h.question(q['text'],q['images']) and
                set(host)=={'question','packet','answer','wait_ns'} and host['question']==key and
                host['packet']==call['packet'] and host['answer']==pin(call) and
                type(host['wait_ns']) is int and host['wait_ns']>=call['local_ns'],'invalid reply or timing')
        answers[key] = call['letter']
    return answers


def matched(phase):
    spec = plan(phase)
    logs = {p:read(HERE/(phase+'-'+p+'.json.gz')) for p in PEERS}
    answers = {p:verify(p,doc,spec) for p,doc in logs.items()}
    e.align(*(doc['gate']['checks'][0] for doc in logs.values()))
    for pair in zip(*(doc['calls'] for doc in logs.values()),strict=True):
        e.align(*pair)
    return spec,logs,answers


def preflight():
    """Which requests have a physically possible answer on BOTH placements? Not a policy."""
    proofs,parts = controls()
    require(proofs==CARD and pin(frames.card())==pin(read(frames.HERE/'card.json')),'different evidence')
    result = dict(protocol=pin(protocol()),physical=proofs,model_calls=0,new_trials=0)
    for phase,(items,rows,grid) in parts.items():
        order,lookup = panels()[phase]
        goals = {(s,g) for s,g,b in grid}
        require({(s,g,b) for s,g,b,_,_ in lookup}==set(grid),'missing physical pairing')
        for s,g,b in grid:
            expected = {'keep':(False,b[-1]),'reroute_b':(False,b[1]),
                        'regrasp_a':(True,b[-1]),'both':(True,b[1])}
            for menu in range(4):
                seen = {}
                for letter in h.LETTERS:
                    option = h.decode(letter,menu)
                    arm,ops = h.route(b,option)
                    require(arm not in seen and ops[1]==('second',option[1]) and
                            ops[0]==(('first','r' if b[1]=='p' else 'p') if option[0] else ('wait',None)),
                            'wrong physical destination')
                    seen[arm] = option
                require(seen==expected,'missing intervention')
        obj = dict(order=pin(order),roster=order['roster'],references=len(lookup),unique=len(order['requests']),
                   starts=len(items)//2,instructions=len(goals),prefixes=len(rows)//4,physical=len(rows))
        for metric in ('strict','witnessed','low_impact'):
            feasible = {k for k,v in grid.items() if any(q[metric] for q in v.values())}
            paired = {(s,g) for s,g in goals if all((s,g,b) in feasible for b in h.base.GOALS)}
            obj[metric] = dict(any_arm=len(feasible),paired=len(paired),
                               both_instructions=sum(all((s,g) in paired for g in h.base.GOALS) for s in {k[0] for k in goals}))
        result[phase] = obj
    return result


if __name__=='__main__':
    require(sys.argv[1:]==['preflight'],'preflight only')
    out = preflight()
    if (HERE/'panel.json').is_file():
        require(pin(out)==pin(read(HERE/'panel.json')),'panel no longer matches')
    print(dump(out).decode())
