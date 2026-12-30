"""One question per unique prompt and RGB pair; no physical judgement in the peer process."""
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-289-rua-handback-frames'))
import audit289 as frames
from audit288 import e
from exam284 import require,read,dump,pin,sha
import vla_diag_rua_feedback_guard as api

PEERS = {'2B':e.prior.host.PROFILE,'8B':e.PEER}
SOURCES = {'2B':{n:(e.prior.HERE/n).read_bytes().replace(b'\r\n',b'\n') for n in e.SOURCES},'8B':e.SOURCES}


def gate(peer,doc,anchor=None):
    call = e.gate if peer=='8B' else e.prior.host.gate
    return call(doc,anchor)


def reference(peer):
    doc = read((e.HERE if peer=='8B' else e.prior.HERE)/'gate.json')
    return gate(peer,doc)


def protocol():
    return dict(schema='paired-feedback-guard-v1',peers=PEERS,order=frames.PLAN,
                sources={p:{n:sha(b) for n,b in src.items()} for p,src in SOURCES.items()},
                scripts={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in
                         (Path(__file__),Path(api.__file__),Path(frames.__file__),Path(frames.frame.__file__))},
                conditions=api.CONDITIONS,menus=api.MENUS)


def plan(phase):
    report,items = frames.panel(phase)
    requests,lookup = api.design(items)
    registered = {x['key'] for x in e.prior.panels()[phase][0]['requests']}
    require(len(lookup)==(96 if phase=='dev' else 3504) and not registered & {r['key'] for r in requests},
            'previously delivered or incomplete panel')
    if phase=='transfer':
        require(not {r['key'] for r in plan('dev')['requests']}&{r['key'] for r in requests},'dev overlap')
    return dict(phase=phase,protocol=pin(protocol()),roster=report['receipts'],requests=requests)


def verify(peer,doc,spec):
    require(peer in PEERS and spec['protocol']==pin(protocol()) and
            set(doc)=={'gate','phase','protocol','plan','calls','host'} and doc['phase']==spec['phase'] and
            doc['plan']==pin(spec) and doc['protocol']==spec['protocol'],'unmatched decision panel')
    gate(peer,doc['gate'],reference(peer))
    results = {}
    for q,c,host in zip(spec['requests'],doc['calls'],doc['host'],strict=True):
        key = q['key']
        require(q['text']==q['text'].strip() and key==api.v.question(q['text'],q['images']) and key not in results,
                'missing or duplicate stimulus')
        e.prior.host.call(c,key,q['text'])
        require(set(host)=={'question','packet','answer','wait_ns'} and host['question']==key and
                host['packet']==c['packet'] and host['answer']==pin(c) and type(host['wait_ns']) is int and
                host['wait_ns']>=c['local_ns'],'inconsistent host')
        results[key] = c['letter']
    return results


def matched(phase):
    spec = plan(phase)
    logs = {p:read(HERE/(phase+'-'+p+'.json.gz')) for p in PEERS}
    answers = {p:verify(p,doc,spec) for p,doc in logs.items()}
    e.align(*(doc['gate']['checks'][0] for doc in logs.values()))
    for pair in zip(*(doc['calls'] for doc in logs.values()),strict=True):
        e.align(*pair)
    return spec,logs,answers


if __name__=='__main__':
    require(sys.argv[1:] in (['dev'],['transfer']),'supply dev or transfer')
    spec = plan(sys.argv[1])
    print('protocol',pin(protocol()),'peers',PEERS)
    print('anchors',{p:reference(p) for p in PEERS})
    print('plan',pin(spec),spec['roster'],len(spec['requests']))
