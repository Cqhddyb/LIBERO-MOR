"""Development-only control receipts. The evaluator and the fixture controller are never exported as workers."""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import sys

import numpy as np

import dev155 as dev
from dev155 import HERE, art, encode, g, geom, need, read, save, sha, tcp
import motion155 as motion
import side155
import oblique155
import hook155
sys.path.insert(0, str(HERE.parent/'codex-145-atlas-ordered-policy'))
from run145 import Observer, metrics, native_truth

RESETS = 'b4635752e606f736a3ce1aedfa042f8324b22e6e442c54ddaff44f2b04802752'
VERSION = 'v4'
CASES = {'v1': (motion, tuple(range(8))), 'v2': (side155, (1, 2, 4, 5)),
         'v3': (oblique155, (1, 2, 5)), 'v4': (hook155, (1, 2))}
INDEX = CASES[VERSION][1]


@lru_cache(None)
def reference():
    rows = read(HERE/'resets.json')
    need(dev.verify(rows) == RESETS, 'development handover changed')
    return rows


def controller(version=VERSION):
    def digest(module):
        return sha(Path(module.__file__).read_bytes().replace(b'\r\n', b'\n'))
    base = digest(motion)
    return base if version == 'v1' else sha(encode([base, digest(CASES[version][0])]))


def identify(i, version=VERSION):
    need(i in CASES[version][1], 'not a changed control')
    request = dev.roster()[i][-1]['request_id']
    return dict(version=version, index=i, request=request, reset=sha(encode(reference()[i])),
                controller=controller(version), horizon=motion.N)


def recount(pair, ops, data, n):
    # Compare the native predicates and motion tapes independently of contact duration.
    need(set(data) == {'states', 'joints', 'commands', 'events', 'clear', 'q_end'} and
         all(g.digest(data[k]) for k in ('states', 'joints', 'commands')), 'incomplete motion')
    free = data['clear']
    need(len(free) == n and set(free) <= {'0','1'}, 'bad withdrawal trace')
    evidence = data['events']
    scores = metrics.score(pair, ops, evidence, horizon=n)
    need(all(a == '0' or b == '0' for a, b in zip(free, evidence['contact'], strict=True)), 'conflicting contact')
    end = art.joint_truth(data['q_end'])
    need(int(evidence['truth'][-1]) == int(end[pair[0]])+2*int(end[pair[1]]), 'terminal joint mismatch')
    names = (*art.LEVELS, 'knob')
    contact = {}
    for op in ops:
        t = scores['contacts'][names[art.axis(op)]]['first']
        k = scores['task']['first_stable'][op]
        contact[op] = t is not None and k is not None and t <= k-2
    clean = not scores['task']['disturbed'] and scores['bystander_minimal']
    withdrew = free[-10:] == '1'*10
    witness = scores['task']['requested_sequence'] and all(contact.values()) and clean and withdrew
    return dict(**scores, contact_by_onset=contact, withdrew=withdrew, witness=witness)


def internal(env, row):
    """Signed contact distances between moving drawers and the other cabinet parts."""
    m, d = env.sim.model._model, env.sim.data._data
    ids = [int(m.jnt_bodyid[np.flatnonzero(m.jnt_qposadr == q).item()]) for q in row['state']['joints'][:3]]
    need(len({m.body_parentid[u] for u in ids}) == 1, 'cabinet parent changed')
    family = set(ids) | {int(m.body_parentid[ids[0]])}
    pairs = []
    for k in range(d.ncon):
        edge = d.contact[k]
        a, b = (int(m.geom_bodyid[i]) for i in edge.geom)
        if a in family and b in family and a != b:
            need(np.isfinite(edge.dist), 'nonfinite contact distance')
            pairs.append([ids.index(k) if k in ids else -1 for k in sorted((a,b))]+[float(edge.dist)])
    return pairs


def trace(env, s, pair, ops, row, n, choose, *, debug=None):
    ids = row['state']['joints']
    ob = Observer(env, s, ids)
    t0 = ob.d.time
    states, qs, commands, truth, contacts, clear = [], [], [], [], [], []
    for t in range(n):
        u = choose(t)
        need(u.shape == (7,) and u.dtype == np.float32 and np.isfinite(u).all() and np.abs(u).max() <= 1, 'bad tape')
        commands.append(u.copy())
        _, digest, q = g.step(env, u.copy(), ids)
        need(abs(ob.d.time-t0-(t+1)/20) < 1e-7, 'simulation clock drift')
        states.append(digest)
        qs.append(q)
        truth.append(native_truth(env.env, s, pair, q))
        contacts.append(ob.tick())
        hit = any((ob.robot[ob.m.geom_bodyid[a]] == 'robot') != (ob.robot[ob.m.geom_bodyid[b]] == 'robot')
                  for a, b in ob.d.contact.geom[:ob.d.ncon])
        clear.append('0' if hit else '1')
        if debug is not None and (t+1) % 5 == 0:
            p, r = tcp(env)
            hit_names = sorted({(ob.m.geom(int(a)).name, ob.m.body(int(ob.m.geom_bodyid[b])).name)
                                for edge in ob.d.contact.geom[:ob.d.ncon] for a, b in (edge, edge[::-1])
                                if ob.robot[ob.m.geom_bodyid[a]] == 'robot' and ob.robot[ob.m.geom_bodyid[b]] != 'robot'})
            debug.append([t+1, p.tolist(), r.tolist(), q, contacts[-1], ob.d.qpos[:9].tolist(), hit_names])
    path = np.stack(commands)
    task = art.score(s, ops, row['state']['q30'], qs, horizon=n)
    events = dict(truth=''.join(truth), contact=''.join(contacts), unrequested=task['unrequested_excursions'],
                  max_mm=ob.mm, max_deg=ob.deg)
    data = dict(states=sha(encode(states)), joints=sha(np.array(qs, dtype='<f8').tobytes()),
                commands=sha(path.astype('<f4').tobytes()), events=events, clear=''.join(clear), q_end=qs[-1])
    need(encode(task) == encode(recount(pair, ops, data, n)['task']), 'inconsistent joint audit')
    return path, data


def verify(rows, version=VERSION):
    scores = []
    for i, row in zip(CASES[version][1], rows, strict=True):
        need(set(row) == {'identity', 'motion'} and encode(identify(i, version)) == encode(row['identity']), 'wrong trial')
        _, pair, op, _ = dev.roster()[i]
        scores.append(recount(pair, (op,), row['motion'], motion.N))
    return scores


def measure(folder):
    dev.stack(folder)
    rows = []
    for i in INDEX:
        s, pair, op, _ = dev.roster()[i]
        key = identify(i)
        slot = folder/str(i)
        slot.mkdir()
        save(slot/'key.json', key)
        env, row = dev.reset(i, slot)
        debug = []
        try:
            need(encode(reference()[i]) == encode(row), 'changed reset')
            save(slot/'initial_contacts.json', internal(env, row))
            planned = list(CASES[VERSION][0].targets(op, s.side, row, tcp(env)[0]))
            need(len(planned) == motion.N, 'wrong control budget')
            path, data = trace(env, s, pair, (op,), row, motion.N,
                               lambda t: motion.command(planned[t], tcp(env)), debug=debug)
        finally:
            env.close()
            save(slot/'tracking.json', debug)
        with (slot/'tape.npy').open('xb') as f:
            np.save(f, path, allow_pickle=False)
        item = dict(identity=key, motion=data)
        save(slot/'item.json', item)
        rows.append(item)
        print(i, op, data['q_end'], sha(encode(item)), flush=True)
    verify(rows)
    save(folder/(VERSION+'.json'), rows)
    return rows


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--measure', type=Path)
    ap.add_argument('--version', choices=CASES, default=VERSION)
    args = ap.parse_args()
    need(not args.measure or args.version == VERSION, 'past controls are read-only')
    rows = measure(args.measure.resolve()) if args.measure else read(HERE/(args.version+'.json'))
    print(sha(encode(rows)))
    for row, score in zip(rows, verify(rows, args.version), strict=True):
        print(row['identity']['index'], score['contact_by_onset'], score['task']['terminal'], score['withdrew'],
              score['task']['disturbed'], score['witness'])
