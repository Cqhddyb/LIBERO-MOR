"""Resolve reset references by frozen condition ID, before seeing any native comparison bits."""
from itertools import combinations
from pathlib import Path
import inspect
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
sys.path[:0] = [str(HERE), str(S/'codex-504-core-handover-classes')]
import project506 as worker
import plan504 as prev
from plan504 import a, need, pin, decode, MIDS
from pace_engine import PACE_REPRESENTATIVE_TASKS

FIRST = 'spatial_00_between_plate_ramekin__init0__s0'
PINS = {
    'vla-diag-four-suite-core-probes/feasibility_audit_summary.json':
        '12dfc45699ebba92aa8688536a9688c70d799805bcb2eeaf10e8846b5b162259',
    'codex-024-rua/pairs.json': '567473b7f1adaf3c9b1b73c03443cd2f4c6bbf447eee1a93ac1064fc72f2b816',
    'codex-487-core-long-request-controls/pilot.json':
        'a276007798d995b17da7f48e4a9b88f7e66e2a1209c36d094a0f962ec725cb77',
    'codex-487-core-long-request-controls/remaining.json':
        '868dfb3491362529ebda99305476383548b2692dfea3d82f5f1037c816de9a03',
}
PRIOR = 'cd9371b340d21b481f3e80db6438671cba30b44b6579b4ced5cce05f560fe4c9'
TRACKS = ('lockstep','pace_budgeted_realtime')
LONG = ('l10_02_mug_microwave_close','l10_07_two_mugs_left_right_plates')


def read_public():
    for path,key in PINS.items():
        need(a.sha(S/path) == key, path)
        yield decode((S/path).read_bytes())


def put(dest, key, h):
    need(key not in dest and worker.valid(h), 'missing or duplicate handover')
    dest[key] = h


def tool_pairs(rows, keys):
    by_track = {t:{} for t in TRACKS}
    for r in rows:
        need(r['track'] in TRACKS and set(r['cpu']) == {'passed','terminal_state_exact','handover_match','score_match'}
             and all(v is True for v in r['cpu'].values()), 'unverified tool row')
        put(by_track[r['track']], r['episode_id'], r['handover'])
    left,right = by_track.values()
    need(left == right and set(left) == keys, 'unmatched tracks')
    return left


def collapse(records, layouts):
    slots = {}
    for k,v in records.items():
        need(worker.valid(v) and slots.setdefault(layouts[k], v) == v, 'inconsistent layout')
    return slots


def support(x,y):
    keys = set(x) & set(y)
    return dict(n=len(keys), exact=sum(x[k] == y[k] for k in keys) if keys else None)


def inputs():
    eps, ledger, firsts, spec = prev.inputs()
    _, ids, slots, masks, external = spec
    old = decode((prev.HERE/'classes.json').read_bytes())
    need(pin(old) == PRIOR and old == prev.seal(old['classes']), '504 proof')
    prev.validate(spec, old['classes'])
    layout = dict(zip(ids, slots, strict=True))
    need(ids[0] == FIRST and eps[0]['seed'] == 61000 and eps[0]['c1_mode'] is None, 'Gate key')
    feasibility, tool, pilot, rest = read_public()
    need(feasibility['audit_passed'] is True and feasibility['manifest_sha256'] ==
         a.MANIFEST_HASH == tool['manifest_sha256'], 'manifest')
    clean, shifted, fixture = {}, {}, {}
    expected = {e['episode_id']:e for e in eps if e['init_index'] == 0 and e['probe'] in ('s0','C1_spatial')}
    for t in feasibility['tasks']:
        for dest, probe, key in ((clean,'s0','s0'),(shifted,'C1_spatial','c1')):
            v = t[f'{key}_init0_handover_sha256']
            if key == 'c1' and t['c1_mode'] is None:
                need(v is None, 'unexpected shifted start')
                continue
            uid = t['task_uid']+'__init0__'+probe
            need(all(t[k] == expected[uid][k] for k in ('suite','task_name','suite_task_index')) and
                 (key == 's0' or t['c1_mode'] == expected[uid]['c1_mode']), 'layout binding')
            put(dest,uid,v)
    need(len(clean) == 20 and len(shifted) == 11 and set(clean)|set(shifted) == set(expected), 'coverage')
    pace = {e['episode_id'] for e in eps if e['probe'] in ('s0','C3a_displacement') and e['init_index'] < 3
            and e['task_uid'] in PACE_REPRESENTATIVE_TASKS}
    rua = tool_pairs(tool['rows'],pace)
    need(len(rua) == 39 and len(collapse(rua,layout)) == 24, 'Pace cells')
    for batch,indices in ((pilot,[0]),(rest,[1,2,3,4])):
        need({(r['task'],r['slot']) for r in batch['rows']} == {(t,i) for i in indices for t in LONG}, 'fixture')
        for r in batch['rows']:
            put(fixture, f"{r['task']}__init{r['slot']}__s0", r['handover'])
    gates = {}
    for m in a.SHARDS:
        path = S/'codex-024-b3/ten_policy'/f'gate03_{m}.json'
        need(a.sha(path) == ledger[m]['gate_sha256'], 'Gate changed')
        gate = decode(path.read_bytes())
        a.validate_gate(m,gate)
        gates[m] = {FIRST:gate['handover_state_sha256']}
    refs = dict(feasible_clean=clean, feasible_c1=shifted, tool=rua, fixture=fixture)
    public = {**refs, 'external_03':dict(zip(ids,external,strict=True)), **gates}
    by_layout = {name:collapse(row,layout) for name,row in public.items()}
    pairs = {f'{x}/{y}':dict(conditions=support(public[x],public[y]), starts=support(by_layout[x],by_layout[y]))
             for x,y in combinations(public,2)}
    schedule = [[name, [[k,d[k]] for k in ids if k in d]] for name,d in refs.items()]
    eligible = set().union(*refs.values())
    need(all(mask[i]=='1' for i,k in enumerate(ids) if k in eligible for mask in masks), 'NC in selected controls')
    return (ledger, firsts, [MIDS,FIRST,schedule], public, pairs, layout,
            {k:[c[i] for c in old['classes']] for i,k in enumerate(ids) if k in eligible})


def verify(rows, plan, public, layout, classes):
    mids, first, schedule = plan
    keys = [(name,k) for name,items in schedule for k,_ in items]
    need(type(rows) is list and len(rows) == len(mids) and all(type(r) is list and len(r)==1+len(keys)
         and all(type(x) is bool for x in r) for r in rows), 'comparison shape')
    # A candidate and a class must map one-to-one locally, even across repeated conditions.
    positive, negative = {}, set()
    for j,(m,vals) in enumerate(zip(mids,rows,strict=True)):
        obs = list(zip(keys,vals[1:],strict=True))
        if m in public:
            obs.append(((m,first),vals[0]))
        for (name,k),same in obs:
            slot, v, col = layout[k], public[name][k], classes[k]
            need(col[j] is not None, 'inapplicable')
            for value,label,ok in [(v,col[j],same),(public['external_03'][k],col[-1],True)]:
                triple = (slot,label,value)
                if not ok:
                    negative.add(triple)
                    continue
                need(positive.setdefault((slot,label),value) == value and
                     positive.setdefault((slot,value),label) == label, 'incompatible positive controls')
    need(not any(positive.get((slot,label)) == value for slot,label,value in negative), 'incompatible negative')


def seal(rows, plan):
    return dict(schema='core-anchors-v1', order=plan[0], first=plan[1], references=pin(plan),
                files=prev.history.PROJECTION_SHA, prior=PRIOR, rows=rows)


def portable():
    return 'import hashlib, json, re\n' + '\n'.join(inspect.getsource(f) for f in
        (worker.check, worker.unique, worker.valid, worker.compare))


if __name__ == '__main__':
    _, _, plan, public, pairs, layout, classes = inputs()
    print(pin(plan), len(classes), len({layout[k] for k in classes}))
    print({k:(v['conditions'],v['starts']) for k,v in pairs.items() if v['starts']['n']})
