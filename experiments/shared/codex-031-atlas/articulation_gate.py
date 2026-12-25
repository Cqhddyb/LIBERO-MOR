"""AT03a candidate parser, independent joint checks and one physics start per graph."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import traceback

import numpy as np

from bank_audit import HERE, ROOMS, encode, need, sha
from native_reset import NEUTRAL, configure, engine, save, seed
from reset_census import prior
import vla_diag_atlas_articulation as art

PROTOCOL = 'AT03a-articulation-and-order-v1'


def audit(path, parse):
    requests = set()
    physical = {}
    contexts, endpoints, programs, semantics = set(), set(), set(), set()
    digest = hashlib.sha256()
    n = Counter()
    for s in art.starts():
        scene = s.scene
        problem,table,kind,_ = ROOMS[scene.room]
        cab = scene.cabinet+'_1'
        stov = 'flat_stove_1'
        free = scene.bystander+'_1'
        init = [['on',o,table+'_slot_'+o[:-2]] for o in (cab,stov,free)]
        init += [['open' if x == s.opened else 'close',cab+'_'+x+'_region'] for x in ('top','middle','bottom')]
        init += [['turnon' if s.knob_on else 'turnoff',stov]]
        seen = {}
        for actions in s.programs():
            m,bddl = s.compile(actions)
            need(m['request_id'] not in requests and m['bddl_sha256'] == sha(bddl.encode()), 'duplicate or BDDL')
            requests.add(m['request_id'])
            digest.update(encode(m)+b'\n')
            need(physical.setdefault(s.id,(m['physical_sha256'],m['seed'])) == (m['physical_sha256'],m['seed']), 'reset')
            path.write_bytes(bddl.encode())
            spec = parse(str(path))
            need(spec['problem_name'] == problem and spec['fixtures'] == {kind:[table],scene.cabinet:[cab],'flat_stove':[stov]}
                 and spec['objects'] == {scene.bystander:[free]} and len(spec['regions']) == 6, 'scene definition')
            need(spec['initial_state'] == init and ' '.join(spec['language_instruction']) == m['instruction'], 'initial or prompt')
            need(spec['goal_state'] == m['predicates'] and not any(p in init for p in spec['goal_state']), 'vacuous')
            clauses = m['instruction'].split(' then ')
            recovered = []
            for phrase in clauses:
                if phrase.endswith('drawer'):
                    verb,_,level,_ = phrase.split()
                    recovered.append([verb,cab+'_'+level+'_region'])
                else:
                    recovered.append(['turn'+phrase.split()[1],stov])
            need(sorted(recovered) == spec['goal_state'], 'clause mismatch')
            need(sorted(spec['obj_of_interest']) == sorted({stov if arg==stov else cab for _,arg in recovered}), 'interest')
            need(spec['regions'][table+'_slot_'+scene.cabinet]['yaw_rotation'] == [-1.570796326795]*2, 'drawer orientation')
            n[len(actions)] += 1
            seen[actions] = bddl.replace(m['instruction'],'<utterance>')
            endpoints.add(m['endpoint_id'])
            semantics.add(tuple(sorted(actions)))
            contexts.add((scene.id,m['endpoint_id']))
            programs.add((scene.id,actions))
        need(all(seen[x] == seen[x[::-1]] for x in seen), 'physical change under reversal')
    counts = [len(physical),len(requests),n[1],n[2],len(contexts),len(programs),len(endpoints),len(semantics)]
    need(counts == [480,2640,1200,1440,240,384,38,20], 'wrong counts '+str(counts))
    return dict(manifest_sha256=digest.hexdigest(), scenes=len(art.SCENES), starts=len(physical),
                requests=len(requests), single=n[1], ordered=n[2], scene_endpoints=len(contexts),
                scene_programs=len(programs), predicate_sets=len(endpoints), operation_sets=len(semantics))


def pilot():
    for k,scene in enumerate(art.SCENES.values()):
        s = art.Start(scene, 0, art.INITIAL[k%4], bool(k//4%2))
        yield s,next(x for x in s.programs() if len(x)==2)


def checks(start, actions, record):
    m = start.compile(actions)[0]
    need(record['request_id'] == m['request_id'], 'mismatched request')
    if 'exception' in record:
        need(set(record) == {'request_id','exception'} and record['exception'].isidentifier(), 'exception')
        return ['exception']
    need(set(record) == {'request_id','trace','end','fixtures','joints','q0','q30','predicate_agreement',
                         'range','mm','degrees','initial_true','goal_hit'},'private fields')
    for k in ['trace','end','fixtures']:
        need(len(record[k])==64 and all(c in '0123456789abcdef' for c in record[k]), 'bad digest')
    need(len(set(record['joints'])) == len(record['joints']) == 4 and
         all(type(x) is int and x>=0 for x in record['joints']), 'joint index')
    need(all(type(record[k]) is bool for k in ('predicate_agreement','initial_true','goal_hit')), 'type')
    need(len(record['range']) == 4 and all(type(v) is float and 0 <= v < float('inf') for v in
          [*record['range'], record['mm'],record['degrees']]),'bad motion')
    good = []
    for k in ('q0','q30'):
        truth = art.joint_truth(record[k])
        if not all(truth[c] for c in start.initial()):
            good.append(k)
        need(not any(truth[c] for c in actions) or record['goal_hit'], 'goal flag')
    if not record['predicate_agreement']:
        good.append('native_mismatch')
    if record['goal_hit'] or not record['initial_true']:
        good.append('initial')
    if max(record['range'][:3]) > .005 or np.degrees(record['range'][3]) > 5:
        good.append('joint_motion')
    if record['mm']>5 or record['degrees']>5:
        good.append('bystander_motion')
    return good


def inspect(env, s, actions, meta):
    e, d, model = env.env, env.sim.data._data, env.sim.model._model
    seed(meta['seed'])
    e.reset()
    cab = s.scene.cabinet+'_1'
    names = [cab+'_'+level+'_level' for level in art.LEVELS]+['flat_stove_1_button']
    ids = [int(model.jnt_qposadr[model.joint(name).id]) for name in names]
    free = e.obj_body_id[s.scene.bystander+'_1']
    bodies = [model.body(e.fixtures_dict[x].root_body).id for x in (cab,'flat_stove_1')]
    fixtures = sha(np.column_stack([model.body_pos[bodies],model.body_quat[bodies]]).astype('<f8').tobytes())
    poses, axes, samples = [], [], []
    trace = hashlib.sha256()
    initial, agreement, goal_hit = True, True, False
    for t in range(31):
        if t:
            e.step(np.array(NEUTRAL))
        state = np.asarray(env.get_sim_state(), dtype='<f8')
        need(np.isfinite(state).all() and not d.warning.number.any(), 'physics warning')
        trace.update(state.tobytes())
        q = d.qpos[ids].tolist()
        samples.append(q)
        truth = art.joint_truth(q)
        # turn_on / turn_off have side effects. Never let diagnostic reads change subsequent frames.
        stove = e.fixtures_dict['flat_stove_1'].object_properties['vis_site_names']
        before = stove.copy()
        try:
            native = {code:bool(e._eval_predicate(s.scene.predicate(code))) for code in truth}
        finally:
            stove.clear(); stove.update(before)
        agreement &= native == truth
        initial &= all(truth[c] for c in s.initial())
        goal_hit |= any(truth[c] for c in actions)
        if t >= 20:
            poses.append(d.xpos[free].copy())
            axes.append(d.xquat[free].copy())
    rotations = np.asarray(axes)
    rotations /= np.linalg.norm(rotations, axis=1, keepdims=True)
    return dict(trace=trace.hexdigest(),end=sha(state.tobytes()),fixtures=fixtures,joints=ids,
                q0=samples[0],q30=samples[-1],predicate_agreement=agreement,initial_true=initial,
                goal_hit=goal_hit,range=np.ptp(samples[20:],axis=0).tolist(),
                mm=float(1000*np.linalg.norm(np.asarray(poses)-poses[0],axis=1).max()),
                degrees=float(np.degrees(2*np.arccos(np.clip(np.abs(rotations @ rotations[0]),0,1))).max()))


def report(bank, rows):
    failures = {}
    for (s,a),r in zip(pilot(),rows,strict=True):
        why = checks(s,a,r)
        if why:
            failures[r['request_id']] = why
    return dict(protocol=PROTOCOL, bank=bank, rows=rows, summary=dict(measured=len(rows),
                passed=len(rows)-len(failures), failures=failures, policy_calls=0))


def run(root):
    root.mkdir(parents=True,exist_ok=False)
    need(configure(root) == prior()['stack'], 'different stack')
    from libero.libero.envs.bddl_utils import robosuite_parse_problem
    bank = audit(root/'parser.bddl',robosuite_parse_problem)
    save(root/'parsed.json',bank)
    print('Native parse:',bank,flush=True)
    rows = []
    for k,(s,a) in enumerate(pilot()):
        m,text = s.compile(a)
        folder = root/f'{k:02d}'
        folder.mkdir()
        p = folder/'task.bddl'
        p.write_bytes(text.encode())
        row = dict(request_id=m['request_id'])
        env = None
        try:
            env = engine(p,m['seed'])
            row.update(inspect(env,s,a,m))
        except Exception as ex:
            (folder/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
            row.update(exception=type(ex).__name__)
        finally:
            if env is not None:
                env.close()
        save(folder/'pilot.json',row)
        rows.append(row)
        print(k,checks(s,a,row),flush=True)
        if 'exception' in row:
            raise RuntimeError('interface error; stopping queue')
    doc = report(bank,rows)
    save(root/'articulation.json',doc)
    print(doc['summary'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    cmd = p.add_mutually_exclusive_group(required=True)
    cmd.add_argument('--run',type=Path)
    cmd.add_argument('--verify',type=Path)
    a = p.parse_args()
    if a.run:
        run(a.run.resolve())
    else:
        raw = a.verify.read_bytes().replace(b'\r\n',b'\n')
        if a.verify.resolve() == HERE/'articulation.json':
            need(sha(raw) == '99ae87e07225cde1c3367e40a8c75902f475a0d67cd4d9166aa6d2eb1c1d15e7', 'published receipt changed')
        doc = json.loads(raw)
        digest = hashlib.sha256()
        for m,_ in art.rows():
            digest.update(encode(m)+b'\n')
        need(digest.hexdigest()==doc['bank']['manifest_sha256'], 'manifest')
        need(encode(report(doc['bank'],doc['rows']))+b'\n'==raw, 'result drift')
        print(sha(raw),doc['summary'])
