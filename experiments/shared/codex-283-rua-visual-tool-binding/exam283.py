"""Make decisions on unique stimuli; join spatial labels only for the sealed outputs."""
from collections import Counter
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import host283 as host
from host283 import worker,read,pin,sha,dump,require
import vla_diag_rua_visual_tool as api


def protocol():
    files = (Path(__file__),Path(host.__file__),Path(api.__file__),Path(api.swap.__file__))
    return dict(schema='paired-display-routing-v1',profile=host.PROFILE,
                scripts={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in files},
                slots_dev=[0,1,2,3],menus={k:list(v) for k,v in api.ALIASES.items()},gray=127,
                order='by_slot_then_goal_then_menu_then_real_before_gray_then_layout_first_occurrence')


def schedule(refs,phase):
    require(phase in ('dev','transfer') and refs and all((r['slot']<4)==(phase=='dev') for r in refs),
            'mixed split')
    stimuli,refs_by_query = api.design(refs)
    sources = {}
    for r in refs:
        for slot,views in enumerate(r['rgb']):
            sources.setdefault(tuple(views),[slot,r['keys'][slot]])
    calls = []
    for key,q in stimuli.items():
        source = None if q['images']==[api.GRAY,api.GRAY] else sources[tuple(q['images'])]
        calls.append(dict(q,key=key,source=source))
    require(len(calls)==4*len(refs)+2*len({r['semantic'] for r in refs}) and
            len(refs_by_query)==len(refs)*8,'unexpected stimulus reuse')
    return dict(phase=phase,protocol=pin(protocol()),roster=pin(refs),requests=calls)


def panels():
    sys.path.insert(0,str(HERE.parent/'codex-282-rua-square-swap'))
    import audit282 as atlas
    report,refs = atlas.recount()
    require(pin(report)==pin(read(atlas.HERE/'card.json')) and report['roster']==pin(refs),'changed selection')
    dev = [r for r in refs if r['slot']<4]
    transfer = [r for r in refs if r['slot']>=4]
    require(len(dev)==16 and not {r['scene'].split('--',2)[2] for r in dev}&
            {r['scene'].split('--',2)[2] for r in transfer},'shared object pair')
    data = {k:(schedule(v,k),v) for k,v in [('dev',dev),('transfer',transfer)]}
    a,b = ({x['key'] for x in v[0]['requests']} for v in data.values())
    require(not a&b,'repeated across splits')
    return data


def meters(doc):
    def summary(ns):
        require(ns and all(type(x) is int and x>0 for x in ns),'missing timing')
        return dict(total_ns=sum(ns),p50_ns=sorted(ns)[(len(ns)-1)//2],p95_ns=sorted(ns)[(95*len(ns)-1)//100])
    return dict(distinct=len(doc['calls']),model=summary([x['local_ns'] for x in doc['calls']]),
                host_wait=summary([x['wait_ns'] for x in doc['host']]),
                input_tokens=sum(x['input_tokens'] for x in doc['calls']),
                letters_distinct=dict(Counter(x['letter'] for x in doc['calls'])))


def evaluate():
    anchor = host.gate(read(HERE/'gate.json'))
    result = dict(protocol=pin(protocol()),anchor=anchor)
    for key,(plan,refs) in panels().items():
        log = read(HERE/(key+'.json.gz'))
        answers = host.verify(log,plan,anchor)
        table = api.card(refs,answers)
        require(table['distinct']==len(log['calls']),'call count')
        result[key] = dict(receipts=pin(log),plan=pin(plan),meter=meters(log),card=table)
    return result


if __name__=='__main__':
    require(len(sys.argv)==1,'no live model access')
    card = evaluate()
    require(dump(card)==dump(read(HERE/'card.json')),'different results')
    print(dump(card).decode())
