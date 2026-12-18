"""CPU-only audit; reconstruct contacts, events and state trace from archived commands."""
import argparse
import hashlib
import json
import os
from pathlib import Path

import numpy as np
from run21 import CELLS, PROBES, SEED, TASK, Observer, ev, oracle, setup
from pi_worker import WEIGHTS, NORM, SOURCE, TOKENIZER, sha
from score21 import score, summarize


def verify_actions(a, raw, row, cut, length):
    count = (length+4)//5
    assert (row['cut'],row['steps'],row['calls']) == (cut,length,count)
    assert (row['queue_before_reset'],row['queue_after_reset']) == (int(cut==130),0)
    assert row['queue'] == ev.digest(np.uint8([4-i%5 for i in range(length)]))
    assert raw.shape == (count,10,7) and a.shape == (length,7)
    assert raw.dtype == a.dtype == np.float32 and np.isfinite(raw).all()
    assert ev.digest(a) == row['actions'] and ev.digest(raw) == row['chunks']
    sent = raw[:,:5].reshape(-1,7)[:length]
    assert row['clipped_sent'] == int(np.sum(abs(sent)>1))
    np.testing.assert_array_equal(a, np.clip(sent,-1,1))


def replay(env, data, cut, actions, record, control=False):
    row,ref,source,old,prefix = data
    ids = oracle.handover(env, ref, row, source)
    assert ev.state_hash(env.get_sim_state()) == old['initial'] == record['initial']
    obs = Observer()
    obs.start(env,row)
    detector = ev.Fingers(env)
    target = row['target']
    j = int(target == row['B'])
    other = obs.names[1-j]
    body = ids[j]
    grasp = oracle.grasp_pose(env.sim.model._model,obs.d,body)[0]
    states = hashlib.sha256()
    masks,values = [],[]
    done_t = confirmed = None
    points = {}
    for t,a in enumerate([*prefix[:cut],*actions],1):
        _,_,done,_ = env.step(a.copy())
        env.sim.forward()
        ev.healthy(env)
        if done and done_t is None:
            done_t = t
        state = env.get_sim_state()
        states.update(np.asarray(state,dtype='<f8').tobytes())
        mask,held = detector.observe()
        now = ev.inside(env,target),ev.inside(env,other)
        obs.record(mask,held,now)
        masks.append({k:int(v) for k,v in mask.items()})
        bits = (obs.runs[-1][1] >> (7*j)) & 127
        assert bool(bits&32) == now[0] and bool(bits&4) == (target in held)
        values.append(bits)
        if t > cut:
            continue
        if t in (36,110,130):
            pt = old['checkpoints'][str(t)]
            points[str(t)] = ev.state_hash(state)
            assert pt['state'] == points[str(t)]
            assert pt['events'] == hashlib.sha256(json.dumps(obs.runs).encode()).hexdigest()
        if t == 36:
            delta = obs.d.site_xpos[obs.hand] - grasp
            assert np.linalg.norm(delta[:2]) <= .03 and .1 <= delta[2] <= .17 and not mask and not any(now)
        if t == 110:
            height = float(obs.d.xpos[body,2])
            assert bits&8 and not any(now)
        if t > 110:
            assert not any(now)
        if t == 130:
            confirmed = all(target not in m for m in masks[-3:])
            assert confirmed and all(target not in m for m in masks[-5:]) and height-obs.d.xpos[body,2] >= .05
    if control:
        assert obs.runs == old['runs'] and old['actions'] == ev.digest(actions)
    else:
        assert points == record['checkpoints'] and done_t == record['source_done']
        assert states.hexdigest() == record['states'] and obs.runs == record['events']
        assert masks == record['contacts']
        expected = old['checkpoints'][str(cut)] if cut else old
        assert record['inputs'] == expected['inputs'] and 0 <= record['max_abs'] <= 1e-6
    scores = score(values[cut:],masks[cut:],target)
    if cut == 130:
        scores.update(regrasp=scores['grasp_first'] is not None,relift=scores['lift_first'] is not None)
    events = hashlib.sha256(json.dumps([obs.runs,masks],sort_keys=True).encode()).hexdigest()
    return dict(confirmed=confirmed, score=scores, events_sha256=events, states=states.hexdigest(),
                verified_steps=len(values), actions=ev.digest(actions), checkpoints=points)


def evaluate(work,cell,control):
    data = setup(work,cell)
    row,_,_,old,_ = data
    env = oracle.make_env(TASK)
    try:
        if control:
            with np.load(work.parent/'phase11/dev/oracle-0-0-drop.npz',allow_pickle=False) as f:
                item = replay(env,data,130,f[cell][130:],old,True)
            assert item['score']['strict'] and item['score']['regrasp'] and item['score']['relift']
            return dict(cell=cell,**item)
        doc = json.loads((work/cell/'record.json').read_bytes())
        assert doc['seed']==SEED and doc['task']==doc['init']==0 and doc['cell']==cell
        assert doc['target']==row['target'] and doc['slot']==row['target_slot']
        gate = json.loads((work/'pi05_gate_5090.json').read_bytes())
        model = doc['model']
        assert model['config']==gate['checkpoint_config_sha256'] and model['checkpoint']==gate['checkpoint_public_id']
        assert [model[k] for k in ('weights','norm','source','tokenizer')] == [WEIGHTS,NORM,SOURCE,TOKENIZER]
        assert model['torch']==gate['torch_version'] and model['openpi']==gate['upstream_commit']
        assert model['native']==[10,7] and model['horizon']==5 and not model['discrete_state_input']
        assert doc['reference']==sha(ev.BASE/'phase4-reference.npz')
        assert set(doc['arms'])==set(PROBES)
        with np.load(work/cell/'actions.npz',allow_pickle=False) as f:
            for arm,(cut,length) in PROBES.items():
                record = doc['arms'][arm]
                a,raw = f[arm],f[arm+'_chunks']
                verify_actions(a,raw,record,cut,length)
                result = replay(env,data,cut,a,record)
                for field in ('events','contacts'):
                    del record[field]
                record.update(result)
        return doc
    finally:
        env.close()


def main(work,control):
    if not __debug__ or os.environ.get('CUDA_VISIBLE_DEVICES') != '':
        raise RuntimeError('Enable assertions and set CUDA_VISIBLE_DEVICES to the empty string')
    rows = []
    for cell in CELLS:
        rows.append(evaluate(work,cell,control))
        print(cell,'verified',flush=True)
    if control:
        result = dict(kind='011-oracle-positive-control',formal_n=0,cells=rows)
    else:
        assert all(r['model'] == rows[0]['model'] for r in rows)
        for a,b in (rows[:2],rows[2:]):
            for key in ('initial','inputs'):
                assert a['arms']['E0'][key] == b['arms']['E0'][key]
        result = dict(kind='021-pi05-development',formal_n=0,accepted=True,model=rows[0]['model'],
                      cells=rows,counts=summarize(rows))
        for row in rows:
            del row['model']
    final = work/('control.json' if control else 'summary.json')
    tmp = final.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    tmp.replace(final)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('work',type=Path)
    p.add_argument('--control',action='store_true')
    args = p.parse_args()
    main(args.work,args.control)
