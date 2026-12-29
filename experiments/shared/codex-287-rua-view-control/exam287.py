"""Complete only the missing 2B view combinations with the original frozen peer."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-283-rua-visual-tool-binding'))
import exam283 as base
from exam283 import host,worker,read,pin,require,sha,dump,api
import vla_diag_rua_view_control as control

ANCHOR = 'c3fe9eb5e381fab6e392743e46eaa4d7dc789b5f8c13e9900ceffa83edf8bb9e'
ORIGINAL = {'dev':'4c2fffa51cd226b555a0e650ab80769a8d3a1a5a37eb7e5c55e44cdb84aef17a',
            'transfer':'0af1ccb9c103ff97af9614f1ade72699c0dea86917336c2345db3c9c614d4da6'}


def sources():
    require(pin(base.protocol())=='6aee42087ea86ae689cde8ad81628ecc5ede7aabba381a6fcdc7755f4203ed2e'
            and pin(worker.profile())==host.PROFILE,'peer drift')
    files = {p:(base.HERE/p).read_bytes().replace(b'\r\n',b'\n') for p in ('host283.py','infer283.py','snapshot.json')}
    path = 'host283.py'
    first = b"layout,key = item['source']"
    last = b'                rgb.append(img.tobytes())'
    require(files[path].count(first)==files[path].count(last)==1,'unclear materialization point')
    files[path] = files[path].replace(first,b"layout,key,original,keep = item['source']").replace(last,last+b'''
        require(type(keep) is int and keep in (0,1) and [sha(v) for v in rgb]==original and
                all(v!=GRAY for v in rgb),'changed original images')
        rgb[1-keep] = GRAY''')
    return files


def protocol():
    return dict(schema='visual-single-view-v1',anchor=ANCHOR,profile=host.PROFILE,original=ORIGINAL,
                files={k:sha(v) for k,v in sources().items()},
                scripts={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in (Path(__file__),Path(control.__file__))})


def missing(plan):
    requests = {}
    for old in plan['requests']:
        if old['source'] is None:
            continue
        for i in (0,1):
            pair = control.partial(old['images'],i)
            key = api.question(old['text'],pair)
            q = dict(text=old['text'],images=pair,source=old['source']+[old['images'],i],key=key)
            prior = requests.setdefault(key,q)
            require(prior['text']==q['text'] and prior['images']==pair,'ambiguous deduplication')
    return dict(phase=plan['phase'],protocol=pin(protocol()),roster=plan['roster'],requests=list(requests.values()))


def panels():
    prior = base.panels()
    known = {q['key'] for plan,_ in prior.values() for q in plan['requests']}
    result = {}
    for phase,(plan,refs) in prior.items():
        require(pin(plan)==ORIGINAL[phase],'unregistered parent')
        spec = missing(plan)
        keys = {q['key'] for q in spec['requests']}
        require(not known & keys and len(keys)==len(spec['requests']),'previously asked or unresolved')
        known.update(keys)
        result[phase] = spec,refs
    return result


def matched(doc,spec):
    answers = host.verify(doc,spec,ANCHOR)
    original = read(base.HERE/(spec['phase']+'.json.gz'))
    require(pin(original)==read(base.HERE/'card.json')[spec['phase']]['receipts'],'different parent')
    prior = {q['question']:q for q in original['calls']}
    for req,reply in zip(spec['requests'],doc['calls'],strict=True):
        ref = prior[api.question(req['text'],req['source'][2])]
        require(all(ref[k]==reply[k] for k in ('prompt','token_digest','input_tokens')),'different text or tokens')
    return answers


def evaluate():
    require(host.gate(read(HERE/'gate.json'))==ANCHOR and pin(base.evaluate())==pin(read(base.HERE/'card.json')),
            'reference drift')
    result = dict(protocol=pin(protocol()),anchor=ANCHOR)
    for phase,(plan,refs) in panels().items():
        doc = read(HERE/(phase+'.json.gz'))
        original = read(base.HERE/(phase+'.json.gz'))
        prior = {q['question']:q['letter'] for q in original['calls']}
        own = matched(doc,plan)
        require(not prior.keys()&own.keys(),'repeated prompt')
        table = control.analyze(refs,dict(prior,**own))
        legacy = api.card(refs,prior)
        for menu,views in table.items():
            for label,old in [('both','real'),('neither','gray')]:
                original_card = legacy['menus'][menu][old]
                require(all(views[label][k]==original_card[k] for k in ('all_eight','by_goal','selected_correct')),
                        'reference recount changed')
            for view in views.values():
                c = view['vs_both']['single']
                require(view['selected_correct']==views['both']['selected_correct']+c['gains']-c['losses'],
                        'gain/loss mismatch')
        result[phase] = dict(plan=pin(plan),receipts=pin(doc),original=pin(original),
                             meter=base.meters(doc),menus=table)
    return result


if __name__=='__main__':
    report = evaluate()
    require(pin(report)==pin(read(HERE/'card.json')),'different estimates')
    print(dump(report).decode())
