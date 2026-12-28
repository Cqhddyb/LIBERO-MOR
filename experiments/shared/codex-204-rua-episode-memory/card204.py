"""Use the existing, independently verified opening readings only. No RGB, scene re-simulation or policy calls."""
import argparse
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-171-rua-handoff-freshness')]
import panel171 as old
import vla_diag_rua_memory as api
from vla_diag_rua_memory import encode, need, pin, read, save
from worker204 import MODES

SOURCE = '0453a5cece83ac4ed1ee8c5d202685349430de6ab04361f1a00761b9220b7d1d'


def build():
    spec,texts = old.frozen()
    need(pin(spec)==SOURCE,'unregistered readings')
    pairs = {}
    for i,(case,c) in enumerate(zip(old.room.PLAN,spec['cells'],strict=True)):
        group,values = old.sensors(case)
        side = 'blocked' if case.fault else 'normal'
        readings = {}
        for tick,key in [(220,'old_opening'),(240,'current')]:
            value = values[tick]['opening']
            need(type(value) is float and 0<=value<=1 and values[tick]['tick']==tick,'invalid sensor')
            readings[tick] = f'{value:.3f}'
            need('Current gripper opening: '+readings[tick] in texts[c['refs'][key]].splitlines(),
                 'different opening representation')
        prefix = pin(old.history()[group]['spec']['prefix'])
        meta = dict(group=group,split='dev' if i<8 else 'transfer',prefix=prefix,early=readings[220])
        pair = pairs.setdefault(group,meta.copy())
        need(side not in pair and all(pair[k]==v for k,v in meta.items()) and case.key==c['condition'],
             'unmatched release history')
        pair[side] = dict(history=case.key,late=readings[240])
    need(set(pairs)==set(range(20)),'unexpected coverage')
    plan = dict(schema=api.VERSION,pairs=[pairs[i] for i in range(20)])
    api.register(plan)
    return plan


def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(build()),'changed plan')
    return plan


def part(plan,stage):
    need(stage in ('pilot','rest'),'stage')
    return dict(plan,pairs=plan['pairs'][:1] if stage=='pilot' else plan['pairs'][1:])


def files(stage):
    return HERE/('pilot.json' if stage=='pilot' else 'rest.json.gz')


def load(plan,stage):
    f = files(stage)
    raw = f.read_bytes().replace(b'\r\n',b'\n') if stage=='pilot' else gzip.decompress(f.read_bytes())
    data = json.loads(raw,object_pairs_hook=api.wire.strict_object)
    need(encode(data)+b'\n'==raw and set(data)==set(MODES),'noncanonical or missing control')
    trial = part(plan,stage)
    for d in data.values():
        api.verify(trial,pin(trial),d)
    return data


def run(stage,work,first):
    plan = locked()
    trial = part(plan,stage)
    need(not files(stage).exists() and not work.exists(),'existing transcript or reservation')
    if stage=='pilot':
        need(first is None,'pilot does not take a previous receipt')
    else:
        need(first==pin(load(plan,'pilot')),'wrong pilot receipt')
    work.mkdir(parents=True)
    docs = {}
    for mode in MODES:
        worker = [sys.executable,'-I','-S',str(HERE/'worker204.py'),mode]
        docs[mode] = api.dispatch(trial,pin(trial),work/mode,worker)
        print(mode,len(docs[mode]['rows']),pin(docs[mode]),flush=True)
    with files(stage).open('xb') as f:
        raw = encode(docs)+b'\n'
        f.write(raw if stage=='pilot' else gzip.compress(raw,mtime=0))
    need(load(plan,stage)==docs,'receipt changed')
    print(stage,pin(docs))


def check_controls(trial,docs):
    """Derive control predictions directly from the panel, without the worker's state machine."""
    expected = {name:[] for name in MODES}
    for pair in trial['pairs']:
        order = ('blocked','normal') if pair['group']%2 else ('normal','blocked')
        for side in order:
            def action(value):
                return 'RETRY' if int(value.replace('.','')) < 750 else 'RETRACT'
            last = action(pair[side]['late'])
            expected['updated'].extend([last,'REFRESH'])
            expected['first_only'].extend([action(pair['early']),'REFRESH'])
            expected['decision_cache'].extend([expected['updated'][0]]*2)
            expected['carry_over'].extend([last,last])
    for name,seq in expected.items():
        need([r['answer'] for r in docs[name]['rows'][3::4]]==seq,'control attribution drift')


def check(write=False):
    plan = locked()
    parts = {stage:load(plan,stage) for stage in ('pilot','rest')}
    for stage,docs in parts.items():
        check_controls(part(plan,stage),docs)
    controls = {}
    for mode in MODES:
        groups = [(part(plan,k),pin(part(plan,k)),v[mode]) for k,v in parts.items()]
        controls[mode] = api.report(groups)
    card = dict(source=SOURCE,roster=pin(plan),bindings={k:pin(v) for k,v in parts.items()},
                controls=controls,new_robot_episodes=0,new_learned_policy_calls=0)
    if write:
        save(HERE/'card.json',card)
    need(encode(read(HERE/'card.json'))==encode(card),'changed diagnostic card')
    return card


def display(card):
    print('204 | stateful process controls only, not learned-policy or physical scores')
    for mode,r in card['controls'].items():
        v = r['results']['transfer']
        print(mode,'| pairs',v['pairs'],'| correct on both',v['appropriate_both'],
              '| refresh both',v['refreshed_both'],'| pass both checks',v['passed_both_checks'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--collect',choices=('pilot','rest'))
    mode.add_argument('--write',action='store_true')
    ap.add_argument('--work',type=Path)
    ap.add_argument('--pilot')
    a = ap.parse_args()
    if a.freeze:
        save(HERE/'plan.json',build())
        print(pin(locked()))
    elif a.collect:
        need(a.work is not None,'private attempt directory required')
        run(a.collect,a.work,a.pilot)
    else:
        report = check(a.write)
        print(pin(report))
        display(report)
