"""One-shot CPU witness and action-only replay. No renderer, no write to physics after handover."""
from __future__ import annotations
import argparse
import importlib
from importlib.metadata import version
from pathlib import Path
import random
import subprocess
import sys
from time import monotonic, sleep

sys.path.insert(0, str(Path(__file__).resolve().parent))
from proof489 import (A, B, OV, OVEN, REGION, CUPS, N, SCHEMA, HERE, ROOT, c, pads, check, digest, encode, read,
                      source, audit486, schedule, pin, review, assess, runs)


def valid(actions):
    import numpy as np
    check(actions.shape==(N,7) and actions.dtype==np.dtype('<f4') and np.isfinite(actions).all() and
          np.abs(actions).max()<=1, 'invalid OSC path')


def worker(store, batch, label, grant, slot, mode):
    stem, task, slots = schedule(label)
    check(slot in slots and mode in ('drive','replay') and read(batch/'grant.json')==[label,grant] and
          read(ticket(store,label,slot))==[label,slot,grant], 'worker authorization')
    work = batch/f'{slot}-{mode}'
    work.mkdir()
    judge = c.initialize(work)
    import numpy as np
    check(c.capacity(store,batch), 'low memory')
    path, rows, init = source(task, audit486.raw_inputs()[0])
    x,y = rows[A,slot], rows[B,slot]
    handover = pads.references()[task,slot]
    actions_file = batch/f'{slot}-drive'/'osc.f32'
    replay = mode=='replay'
    if replay:
        commands = np.fromfile(actions_file,dtype='<f4').reshape(N,7)
        valid(commands)
    else:
        from motion489 import Arm
        program = importlib.import_module(stem).program
    random.seed(y['seed'])
    np.random.seed(y['seed'])
    env = judge.make_deterministic_env(path, use_camera=False)
    try:
        m,d = env.sim.model._model,env.sim.data._data
        monitor = judge.FourSuiteFingerMonitor(env, ordered_candidates=y['primary_targets'])
        ids = pads.raw_index(m)
        bids = [m.body(name+'_main').id for name in CUPS]
        log, pos, submitted, states, contacts, preds, raw_cups, raised, upright = [],[],[],[],[],[],[],[],[]
        start = bot = gen = None
        def capture():
            t = len(states)+1
            check(t<=N and c.capacity(store,batch), 'worker stop')
            states.append(judge.state_sha256(env.get_sim_state()))
            raw = pads.raw_counts(d,m,ids)
            measured = monitor.observe(t)[0]
            check([int(bool(a+b))+2*int(bool(f+g)) for a,b,f,g in raw]==[measured.get(k,0) for k in CUPS],
                  'finger mask disagreement')
            contacts.append(measured)
            raw_cups.append(raw)
            flags = c.atoms(m,d,task)
            check(flags==tuple(judge.eval_predicate_conjunction(env,[item]) for ep in (x,y) for item in ep['goal_predicates'])
                  and all(flags[:2])==bool(env.check_success()) and
                  all(flags[2:])==judge.eval_predicate_conjunction(env,y['goal_predicates']), 'atom discrepancy')
            preds.append(flags)
            raised.append((d.xpos[bids,2]-start[:,2]>=.035).tolist())
            upright.append((d.xmat[bids,8]>=np.cos(np.pi/6)).tolist())
            if not replay:
                tcp,rot = bot.tcp()
                gap = np.linalg.norm(d.geom_xpos[ids[1, True]]-d.geom_xpos[ids[2, True]])
                door = float(d.qpos[m.jnt_qposadr[m.joint(OV+'_microjoint').id]]) if task==OVEN else None
                log.append([bot.phase,bot.aim.tolist(),tcp.tolist(),rot.tolist(),float(gap),d.xpos[bids].tolist(),
                            d.xmat[bids,8].tolist(),door])
        def step(obs):
            nonlocal bot,gen,start
            i = len(submitted)
            check(i==obs['steps'] and obs['instruction']==y['instruction'] and i<N, 'clock drift')
            if i:
                capture()
            else:
                check(judge.state_sha256(env.get_sim_state())==handover, '487 handover mismatch')
                start = d.xpos[bids].copy()
                if not replay:
                    bot = Arm(env)
                    gen = program(bot)
                    pos.append([bot.start.tolist(),bot.initial.tolist(),start.tolist()])
                    if task==OVEN:
                        site = m.site(REGION).id
                        pos.append([d.site_xpos[site].tolist(),d.site_xmat[site].tolist()])
                    else:
                        pos.append([bot.pos(obj).tolist() for obj in y['allowed_receivers']])
            act = commands[i] if replay else next(gen)
            check(act.shape==(7,) and act.dtype==np.dtype('<f4') and np.isfinite(act).all() and np.abs(act).max()<=1,
                  'invalid action before clipping')
            submitted.append(act.copy())
            return act
        result = judge.run_audited_episode(env,y,np.asarray(init[slot]),step,record_actions=True)
        capture()
        if not replay:
            check(next(gen,None) is None, 'extra command')
        actions = result.pop('_executed_actions')
        valid(actions)
        check(len(states)==N and result['handover_state_sha256']==handover and
              result['terminal_state_sha256']==states[-1] and digest(actions.tobytes())==result['executed_actions_sha256'] and
              actions.tobytes()==np.stack(submitted).tobytes()==result.pop('_raw_actions').tobytes(), 'path drift')
        if not replay:
            with actions_file.open('xb') as f:
                f.write(actions.tobytes())
            c.save(work/'diagnostic.json',dict(geometry=pos,servo=log))
        else:
            check(commands.tobytes()==actions.tobytes(), 'modified replay')
        evidence = dict(states=states,contacts=contacts,raw=raw_cups,preds=preds,raised=raised,upright=upright,official=result)
        c.save(work/'evidence.json', evidence)
        keys = sorted(set().union(*contacts))
        events = dict(atoms=list(map(runs,zip(*preds))),
            contact={k:[runs([bool(mask.get(k,0)&b) for mask in contacts]) for b in (1,2)] for k in keys},
            raised={k:runs(z) for k,z in zip(CUPS,zip(*raised))}, upright={k:runs(z) for k,z in zip(CUPS,zip(*upright))})
        summary = assess(task,events)
        check(all(encode(result['score'][k])==encode(v) for k,v in summary['score'].items()), 'official score discrepancy')
        record = dict(task=task,slot=slot,handover=handover,terminal=states[-1],actions=result['executed_actions_sha256'],
                      events=events,result=summary,trace=digest(encode(evidence)))
        c.save(work/'record.json',record)
    finally:
        env.close()


def ticket(store,label,slot):
    stem,task,_ = schedule(label)
    return store/('witness489-'+digest(encode([SCHEMA,stem,task,slot])))


def issue(store, batch, label, grant):
    stem, _, slots = schedule(label)
    if slots!=[0]:
        dev = stem+'-dev'
        check(review(read(HERE/(dev+'.json')),dev)==[True], 'no successful development witness')
    check(not batch.exists() and not any(ticket(store,label,i).exists() for i in slots), 'already issued')
    ready, stop = 0, monotonic()+300
    while ready<3:
        check(monotonic()<stop, 'admission timeout')
        ready = ready+1 if c.capacity(store,batch,11) else 0
        if ready<3:
            sleep(3)
    batch.mkdir()
    c.save(batch/'grant.json',[label,grant])
    records = []
    for slot in slots:
        check(pin(label)==grant and c.capacity(store,batch,8.8), 'stop before group')
        c.save(ticket(store,label,slot),[label,slot,grant])
        for mode in ('drive','replay'):
            check(c.capacity(store,batch,8.8) and pin(label)==grant, 'stop before worker')
            print(label,slot,mode,flush=True)
            subprocess.run([sys.executable,'-B','-I','-u',str(HERE/'robot489.py'),label,'--issue',grant,
                            '--store',str(store),'--slot',str(slot),'--mode',mode],check=True)
        drive, replay = (batch/f'{slot}-{mode}' for mode in ('drive','replay'))
        row = read(drive/'record.json')
        check(encode(row)==encode(read(replay/'record.json')) and
              (drive/'evidence.json').read_bytes()==(replay/'evidence.json').read_bytes(), 'independent replay mismatch')
        row['replay'] = read(replay/'record.json')['trace']
        records.append(row)
        print(slot,'verified',row['result'],flush=True)
    complete = dict(schema=SCHEMA,label=label,grant=grant,rows=records)
    review(complete,label)
    c.save(batch/'complete.json',complete)
    print('complete',digest(encode(complete)),flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('label')
    cli.add_argument('--store',type=Path)
    cli.add_argument('--issue')
    cli.add_argument('--mode',choices=('drive','replay'))
    cli.add_argument('--slot',type=int)
    arg = cli.parse_args()
    grant = pin(arg.label)
    if arg.store is None and arg.issue is None:
        print(grant)
    else:
        check(grant==arg.issue and sys.version.split()[0]=='3.10.22' and sys.flags.isolated and sys.flags.dont_write_bytecode
              and all(version(k)==v for k,v in c.STACK.items()) and Path.cwd().resolve()==ROOT, 'stack or grant')
        store = arg.store.resolve(strict=True)
        batch = store/('robot489-'+arg.label)
        if arg.mode:
            worker(store,batch,arg.label,grant,arg.slot,arg.mode)
        else:
            issue(store,batch,arg.label,grant)
