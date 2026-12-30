"""Reconstruct the two input panels and score four readouts from immutable sources."""
from functools import lru_cache
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
OLD = SHARED/'codex-300-rua-live-split'
sys.path[:0] = [str(HERE),str(OLD),str(SHARED/'codex-284-rua-paired-routers'),str(HERE.parents[2]/'scripts')]
import host306 as host
from host306 import need, encode, pin, sha
import plan300 as prev
import audit300
import recount300 as second
import exam284
import vla_diag_rua_return_probes as api

BASE = 'efa00a217dc99d12166e4723156acd2b1a675bf5ba519258b2fdf9618e27111e'
ROSTER = '6aa027a73ea36d866242928a075866aceb8075acd79cd20071e074cae3c6ef5a'
PHASES = ('dev','transfer')


def raw(p):
    return p.read_bytes().replace(b'\r\n',b'\n')


def sources():
    need(sha(raw(OLD/'worker300.py'))==BASE and exam284.PEER==host.peer.ORIGIN,'different inference code')
    # Do not change inference or replay old questions. Only the accepted tool argument changes.
    worker = exam284.replace_one(OLD/'worker300.py', "('retry_first','second_to_basket')", "('selection',)")
    core = {k:exam284.SOURCES[k] for k in ('infer283.py','snapshot.json')}
    need(pin(json.loads(core['snapshot.json']))==prev.WEIGHTS,'unregistered checkpoint')
    return dict(core, **{'worker306.py':worker,'host306.py':raw(HERE/'host306.py')})


SOURCES = sources()
DEPLOY = pin({k:sha(v) for k,v in SOURCES.items()})


def anchor():
    old = json.loads(raw(OLD/'gate.json'))
    need(host.peer.gate(old['profile'],old['checks'])==old and
         old['anchor']=='90fe64583cdf75ce0adb5bb7e5d0e151d811218ca28c956c3819b1d251666b14','changed bool gate')
    profile = dict(old['profile'],runner=sha(SOURCES['worker306.py']))
    return pin([profile,[dict(c,local_ns=0) for c in old['checks']]])


ANCHOR = anchor()


def gate(doc):
    need(doc['anchor']==ANCHOR and doc['profile']['runner']==sha(SOURCES['worker306.py']) and
         set(doc)=={'anchor','profile','checks'} and
         pin([doc['profile'],[dict(c,local_ns=0) for c in doc['checks']]])==ANCHOR,'mismatched peer gate')
    for c in doc['checks']:
        host.peer.check(c)


def protocol():
    return pin(dict(schema=api.SCHEMA,deploy=DEPLOY,anchor=ANCHOR,roster=ROSTER,
                    code=[sha(raw(Path(x))) for x in (__file__,api.__file__,second.__file__)]))


@lru_cache(None)
def build(phase):
    need(phase in PHASES and pin(prev.public())==ROSTER,'wrong hand-back roster')
    dev = phase=='dev'
    roster = prev.public()[:16] if dev else prev.public()[16:]
    controls = audit300.reference()[:32] if dev else audit300.reference()[32:]
    requests, lookup = [], []
    for j,q in enumerate(roster):
        t = controls[4*(j//2)]['ticket']
        need(q['index']==j+(0 if dev else 16) and q['initial']==t['branch'] and
             q['slot']==t['slot'] and q['handback']==t['handback'] and q['reset']==t['reset'] and
             q['goal']==prev.h.base.GOALS[j%2], 'image assignment drift')
        for field in api.FIELDS:
            blind = field=='location'
            if blind and j%2:
                continue  # only one goal-independent question per frame and coding
            text = None if blind else prev.h.instruction(q['objects'],q['goal'])
            keys = {}
            for code in api.CODES:
                prompt = api.prompt(q['objects'][0],text,field,code)
                key = prev.h.question(prompt,q['rgb'])
                requests.append(dict(key=key,text=prompt,images=q['rgb'],capture=t['capture']))
                keys[code] = key
            lookup.append((j,field,keys))
    need(len({r['key'] for r in requests})==len(requests)==(112 if dev else 4088), 'duplicate input')
    need(len({r['capture'] for r in requests})==len(roster)//2, 'missing camera record')
    plan = dict(phase=phase,protocol=protocol(),anchor=ANCHOR,requests=requests,
                roster=audit300.old.VIEWS[int(not dev)])
    return plan, lookup


def unique():
    sys.path.insert(0,str(SHARED/'codex-296-rua-explicit-recovery'))
    import exam296 as e
    old = [x for f in (e.e,e.exam287,e) for x,_ in f.panels().values()]
    old.extend([e.exam292.plan(),*(e.exam.plan(k) for k in PHASES)])
    existing = {r['key'] for doc in old for r in doc['requests']}
    prompts = {sha(r['text'].encode()) for doc in old for r in doc['requests']}
    for phase in PHASES:
        _,logs,_ = second.inputs(phase)
        existing.update(r['question'] for r in logs['calls'])
        prompts.update(r['prompt'] for r in logs['calls'])
    all_q = [r for phase in PHASES for r in build(phase)[0]['requests']]
    need(len({r['key'] for r in all_q})==len(all_q)==4200 and
         all(r['key'] not in existing and sha(r['text'].encode()) not in prompts for r in all_q),
         'repeated prior question or prompt')
    return len(existing), len(prompts)


def label(controls, q):
    # Never infer placement from the commanded branch. Check all four measured prefixes.
    statuses = {second.physical(row,q['goal'])['start'] for row in controls}
    need(len(controls)==4 and len(statuses)==1 and
         all(row['ticket']['handback']==q['handback'] for row in controls),'unmatched physical label')
    status, = statuses
    if status in api.UNKNOWN:
        return status
    need(status in ('ready','wrong_bin'),'unknown placement class')
    return 'basket' if (q['goal'][1]=='r')==(status=='ready') else 'tray'


def score(phase, doc):
    plan, order = build(phase)
    gate(doc['gate'])
    answers = host.audit(doc,plan,ANCHOR)
    _,_,controls = second.inputs(phase)
    roster = prev.public()[:16] if phase=='dev' else prev.public()[16:]
    actual = [label(controls[4*(j//2):4*(j//2)+4],q) for j,q in enumerate(roster)]
    cells = []
    for j,field,keys in order:
        q = roster[j]
        target = None if field=='location' else ('basket' if q['goal'][1]=='r' else 'tray')
        cells.append(dict(reset=q['reset'],frame=pin(q['rgb']),actual=actual[j],field=field,target=target,
                          **{code:answers[key] for code,key in keys.items()}))
    return dict(phase=phase,plan=pin(plan),receipt=pin(doc),cells=pin(cells),
                worker_ns=sum(c['local_ns'] for c in doc['calls']),host_wait_ns=sum(w['wait_ns'] for w in doc['host']),
                new_policy_rollouts=0, **api.summarize(cells))


if __name__=='__main__':
    if sys.argv[1:]==['plan']:
        print('distinct previous questions / prompts',*unique())
        print('deploy',DEPLOY,'gate',ANCHOR,'protocol',protocol())
        for phase in PHASES:
            spec = build(phase)[0]
            print(phase,pin(spec),spec['roster'],len(spec['requests']))
    else:
        phase, = sys.argv[1:]
        need(phase in PHASES,'unknown phase')
        result = score(phase,host.read(HERE/(phase+'.json.gz')))
        need(pin(result)==pin(json.loads((HERE/(phase+'-card.json')).read_bytes())),'card mismatch')
        print(pin(result),json.dumps(result,indent=2))
