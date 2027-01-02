"""Register a late interruption by actual command content, never by run name or nonce."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-485-rua-carry-supervisors')]
import panel485 as panel
from panel485 import clock, peer, sha, digest, need, canonical, valid, read, save, source
from plan484 import base, ROOT
from compensate476 import task, card
import vla_diag_rua_live_carry as tool

PHASES = ('pilot','rest')
STARTS = (1,6,8,15)
PILOT = (0,2,1,3)
OLD = '33049da6228138e7da08301cefb77727e0a939abd94cce83569bd3636b23f611'
CLOSED = 'f68077f4304dfe29ad3cba08e64b42ad29ea5996d205d6be805cb7fd773b762b'


def history():
    # The public registry is a subset of the private reservation store.
    plan = read(panel.HERE/'plan.json')
    turns = read(panel.HERE/'turns.json')
    need(digest(plan) == OLD and digest(turns) == CLOSED and peer.gate() == panel.GATE, '8B history drift')
    seen = panel.history()
    for meta, turn in zip(plan['registration'],turns,strict=True):
        need(meta['header'] == turn['header'] and meta['packet'] == turn['packet'], 'reply substitution')
        panel.prev.old.lift.register(seen,meta)
    need({k:len(v) for k,v in seen.items()} == dict(header=836,packet=816,key=708), 'missing history')
    return seen


def previous():
    inputs = clock.reg.prior()
    p = read(clock.HERE/'plan.json')
    data = base.parent.ref.read(clock.HERE/'physical.json.gz')
    need(digest(p) == clock.DESIGN and clock.reg.check_table(p,data,inputs) == clock.PHYSICAL, 'old path drift')
    seen = clock.reg.history(inputs)
    for u in data['units']:
        token = u['motion']['commands']
        need(token not in seen, 'overlap before live study')
        seen.add(token)
    return inputs[0][1], seen


def grid(phase):
    need(phase in PHASES, 'unknown phase')
    return [(i,j,lost,(n+j)%2 == 0) for n,i in enumerate(STARTS) for j in range(4)
            if (j == PILOT[n]) == (phase == 'pilot') for lost in card.LOSSES]


def sources():
    files = (Path(__file__), HERE/'physical492.py', Path(tool.__file__), Path(panel.__file__),
             Path(peer.__file__), Path(peer.src.__file__), Path(peer.wire.__file__))
    return {**base.sources(), **{p.relative_to(ROOT).as_posix():source(p) for p in files}}


def batch(plan,phase):
    return 'batch-'+digest([j['key'] for row in plan['points'][phase] for j in row['branches']])


def keys(plan,phase):
    return [batch(plan,phase)] + [k for row in plan['points'][phase] for j in row['branches']
                                 for k in base.identities(j['key'])]


def design(store=None):
    groups, seen = previous()
    before = digest(sorted(seen))
    actor = read(panel.HERE/'plan.json')['actor']
    other = history()
    spec = dict(version=tool.VERSION, sources=sources(), host=base.parent.host_pin(), actor=actor,
                actions=before, calls=digest({k:sorted(v) for k,v in other.items()}), points={},
                views=[list(x) for x in base.VIEWS], onset=tool.START, ticks=task.TICKS, wall_ns=task.WALL_NS)
    tapes, prefixes = {}, set()
    frozen = None if store else read(HERE/'plan.json')['points']
    for phase in PHASES:
        rows = []
        for n,(index,role,lost,positive) in enumerate(grid(phase)):
            meta = task.generate(index,role)[0]
            group = groups[index]
            start = digest(group['screens'][0]['start'])
            unit = group['units'][role]
            original = unit['motion']
            need(start == original['start'], 'unmatched source')
            branches = []
            for patch in (False,True):
                if store:
                    tape, proof = tool.intervene(base.skill(store,unit),lost,patch)
                else:
                    proof = frozen[phase][n]['branches'][int(patch)]['proof']
                out = proof['delivered']
                need(set(proof) == {'source','delivered','prefix','nonplanar','changed'} and
                     all(valid(proof[k]) for k in ('source','delivered','prefix','nonplanar')) and out not in seen
                     and proof['source'] == original['commands'] and proof['changed'] ==
                     list(range(132,132+lost))+(list(range(146,154)) if patch else []), 'old or altered action')
                seen.add(out)
                key = digest([start,out])
                if store:
                    tapes[key] = tape
                branches.append(dict(key=key, proof=proof, index=index, role=role, start=start,
                                     request=meta['request'], bddl=meta['bddl'], patch=patch, lost=lost))
            a,b = [j['proof'] for j in branches]
            need(a['prefix'] == b['prefix'] and a['prefix'] not in prefixes and a['nonplanar'] == b['nonplanar'],
                 'not a unique paired point')
            prefixes.add(a['prefix'])
            rows.append(dict(positive=positive, branches=branches))
        spec['points'][phase] = rows
    all_keys = sum((keys(spec,p) for p in PHASES), [])
    need(len(all_keys) == len(set(all_keys)) == 194 and len(prefixes) == 32, 'identity count')
    if not store:
        need(canonical(read(HERE/'plan.json')) == canonical(spec), 'changed contract')
    return spec, groups, tapes


def query(row, images, um, live):
    need(type(live) is bool and type(um) is int and len(set(images)) == len(images) == 3 and
         all(valid(x) for x in images), 'bad question')
    j = row['branches'][0]
    instruction = task.generate(j['index'],j['role'])[0]['instruction']
    msg = tool.question(instruction,row['positive'],um if live else None)
    return dict(text=msg, images=images, header=sha(peer.wire.header(msg,images)))


def verify_turn(row, hand, live, t, seen):
    j = query(row, hand['views'], hand['um'], live)
    entry = panel.bind(j, t['packet'])
    panel.prev.old.lift.register(seen, entry)
    value = peer.src.check_turn(t, j['text'], j['images'], 'feedback', read(panel.prev.MODEL/'gate.json'))
    return tool.answer(value,row['positive'],hand['um'])['write']
