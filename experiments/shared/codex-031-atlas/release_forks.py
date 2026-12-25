"""AT09g. Can the other release tool recover at the exact same physical prefix? CPU only."""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

from bank_audit import HERE, bank, encode, need, sha
from native_reset import configure, save
from reset_census import prior
import layouts_agent as layouts
import live_agent as live
import pose_controls as pc

PROTOCOL = 'AT09g-release-counterfactual-v1'
TOOLS = ('RETRY', 'RETRACT')


def inputs(group):
    if group == 'dev':
        return layouts.development()['rows'], layouts.DEV
    need(group == 'rest', 'unknown group')
    raw = (HERE/'layouts_agent.json').read_bytes().replace(b'\r\n', b'\n')
    rows = json.loads(raw)['rows']
    need(encode(layouts.report(rows, HERE/'worker_check.json'))+b'\n' == raw, 'parent receipt drift')
    return rows, sha(raw)


def reason(normal, fault):
    need(normal['fault'] is False and fault['fault'] is True and
         all(normal[k] == fault[k] for k in ('init', 'goal', 'switch')), 'not a matched pair')
    if live.paired([normal, fault], 1, 220)['matched'] != 1:
        return 'prefix_mismatch'
    p = fault['physical']
    if p['changed'] != list(range(221, 241)):
        return 'no_intervention'
    if normal['physical']['held']:
        return 'normal_bilateral'
    if p['target_mask'] != 3:
        return 'target_not_held'
    if live.count([fault])['both_correct'] != 1:
        return 'wrong_route'
    return 'eligible'


def key(row, tool):
    p = row['physical']
    return sha(encode([live.JAW, row['init'], row['goal'], p['prefixes']['240'],
                       live.words(row)[:2], tool, 40, pc.VERSION]))


def schedule(rows):
    need(len(rows) % 2 == 0, 'missing control')
    inventory, jobs = [], {}
    for normal, fault in zip(rows[::2], rows[1::2], strict=True):
        why = reason(normal, fault)
        original = live.words(fault)[2]
        cell = dict(normal=normal['key'], fault=fault['key'], reason=why, original=original)
        if why == 'eligible':
            cell['branches'] = {}
            for tool in TOOLS:
                if tool == original:
                    token = fault['key']
                else:
                    token = key(fault, tool)
                    jobs.setdefault(token, (fault, tool))
                cell['branches'][tool] = token
        inventory.append(cell)
    need(set(jobs).isdisjoint(r['key'] for r in rows), 'primary overlap')
    return inventory, jobs


def equivalent(parent, phys):
    p = parent['physical']
    return (phys['prefixes'] == p['prefixes'] and phys['target_mask'] == p['target_mask'] == 3
            and phys['held'] == p['held'] and phys['grip_blocks'][:12] == p['grip_blocks'][:12])


def readout(phys, goal):
    term = phys['process']['terminal']
    return dict(strict=term['strict'], strict20=term['strict20'], supported=phys['endpoint']['supported'][goal])


def check_branch(branch, token, parent, tool):
    need(set(branch) == {'key','parent','tool','physical','replay','receipts'} and branch['key'] == token
         and branch['parent'] == parent['key'] and branch['tool'] == tool and token == key(parent, tool),
         'unregistered alternative')
    p = branch['physical']
    need(set(p) == {'process','endpoint','motion','commands','states','held','target_mask','prefixes','grip_blocks'}
         and branch['replay'] == sha(encode(p)), 'bad replay')
    need(len(p['grip_blocks']) == 14 and p['grip_blocks'][-2:] == ([-1,-1] if tool == 'RETRY' else [1,1]),
         'wrong release tool')
    base = {k:p[k] for k in ('process','endpoint','motion','commands','states')}
    base['prefix'] = p['prefixes']['140']
    i, g = parent['init'], parent['goal']
    pc.check_row(i,g,dict(init=i, goal=g, key=token, receipts=branch['receipts'], physical=base,
                          replay=sha(encode(base))), lambda t:token)


def report(group, branches):
    rows, parent_pin = inputs(group)
    inventory, jobs = schedule(rows)
    need([b['key'] for b in branches] == list(jobs), 'missing, reordered or duplicate fork')
    evidence = {r['key']:r['physical'] for r in rows}
    for b in branches:
        check_branch(b,b['key'],*jobs[b['key']])
        evidence[b['key']] = b['physical']
    counts = Counter()
    for cell, parent in zip(inventory, rows[1::2], strict=True):
        if cell['reason'] != 'eligible':
            continue
        arms = {t:evidence[k] for t,k in cell['branches'].items()}
        cell['matched'] = all(equivalent(parent,p) for p in arms.values())
        if not cell['matched']:
            counts['mismatched'] += 1
            continue
        counts['paired'] += 1
        counts['natural_reused'] += int(cell['original'] in TOOLS)
        outcomes = {t:readout(p,parent['goal']) for t,p in arms.items()}
        outcomes['original'] = readout(parent['physical'],parent['goal'])
        cell['outcomes'] = outcomes
        retry, retreat, factual = (outcomes[t]['strict'] for t in (*TOOLS,'original'))
        counts[('neither','retract_only','retry_only','both')[2*int(retry)+int(retreat)]] += 1
        counts['rescued_by_retry'] += int(not factual and retry)
        counts['rescued_by_retract'] += int(not factual and retreat)
        counts['original_success'] += int(factual)
        for t in TOOLS:
            for metric in ('strict','strict20','supported'):
                counts[t+'_'+metric] += int(outcomes[t][metric] is True)
                counts[t+'_'+metric+'_defined'] += int(outcomes[t][metric] is not None)
    stats = {k:counts[k] for k in ('paired','mismatched','natural_reused','retry_only','retract_only','both','neither',
                                   'rescued_by_retry','rescued_by_retract','original_success')}
    stats.update(counts)
    stats.update(registered_faults=len(inventory), reasons=dict(Counter(r['reason'] for r in inventory)),
                 fresh=len(jobs), cpu_replays=len(branches), policy_calls=0,
                 retry_rescue_fraction=counts['rescued_by_retry']/counts['paired'] if counts['paired'] else None)
    return dict(protocol=PROTOCOL, group=group, source=parent_pin, summary=stats, inventory=inventory, branches=branches)


def episode(env, parent, tool, plans=None, replay=None):
    t = pc.request(parent['init'],parent['goal'])
    target = bank.inst(t.scene.assignments(t.goal)[0][0])
    rec = pc.TransferRecorder(env,t.scene_id,t.goal,pc.N)
    commands, states, codes = [], [], []

    def step(requested):
        tick = len(states)+1
        cmd = live.actuate(requested, tick, True) if replay is None else requested
        need(cmd.shape == (7,) and cmd.dtype == np.float32 and np.isfinite(cmd).all() and abs(cmd).max() <= 1,
             'invalid command')
        commands.append(cmd.copy())
        raw,_,_,_ = env.env.step(cmd.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        rec.tick(cmd[-1])
        if tick > pc.N-10:
            codes.append(pc.atom_codes(env,rec,t.scene))
        return raw

    receipts = None
    if replay is None:
        choices = live.words(parent)[:2]
        # Exactly the original visual skills. The final 40 ticks use a forced tool, never a goal lookup.
        targets = live.segment(plans,choices[:1],[],-1) + live.segment(plans,choices,[],1)
        targets += live.segment(plans,choices+[tool],[],1)
        api = pc.Exam('frozen pose controls',env.env._get_observations(),step,budget=pc.N,rgb=False)
        receipts = asyncio.run(pc.execute(api,targets))
    else:
        need(replay.shape == (pc.N,7), 'wrong replay length')
        for u in replay:
            step(u)
    actions = np.asarray(commands,dtype='<f4')
    need(actions.shape == (pc.N,7) and np.all(actions[220:240,-1] == 1), 'wrong held prefix')
    grip = -1 if tool == 'RETRY' else 1
    need(np.all(actions[240:,-1] == grip), 'different gripper program')
    process = rec.finish()
    need(process.pop('clock')['full']['complete_calls'] == 0, 'unexpected model calls')
    result = dict(process=process, endpoint=pc.terminal_readout(codes,None),
                  motion=pc.motion([p[:3] for p in rec.poses[target]],rec.fingers,target),
                  commands=sha(actions.tobytes()), states=sha(encode(states)),
                  target_mask=rec.fingers[239].get(target,0),
                  held=sorted(k for k,v in rec.fingers[239].items() if v == 3),
                  grip_blocks=[int(actions[k,-1]) for k in range(19,pc.N,20)],
                  prefixes={str(k):[sha(actions[:k].tobytes()),sha(encode(states[:k]))] for k in (140,220,240)})
    return result, receipts, actions


def run_one(root, group, token, parent, tool, source=None):
    t = pc.request(parent['init'],parent['goal'])
    folder = root/token
    replay = source is None
    plans = commands = None
    if replay:
        need(not (folder/'replay.json').exists(), 'already replayed')
        commands = np.load(folder/'actions.npy',allow_pickle=False)
    else:
        plans = live.programs(source/f'vision{t.init}.json',live.source_pins()[t.init])
        folder.mkdir()
        save(folder/'lock.json',dict(key=token,parent=parent['key'],tool=tool))
        with (folder/'episode.bddl').open('xb') as f:
            f.write(t.scene.compile(t.init,t.goal)[1].encode())
    env = pc.smoke.handover(t,folder,None)
    try:
        data, receipts, actions = episode(env,parent,tool,plans,commands)
    finally:
        env.close()
    if replay:
        need(encode(data)+b'\n' == (folder/'primary.json').read_bytes(), 'physical replay mismatch')
        save(folder/'replay.json',sha(encode(data)))
        return
    save(folder/'primary.json',data)
    with (folder/'actions.npy').open('xb') as f:
        np.save(f,actions,allow_pickle=False)
    subprocess.run([sys.executable,str(Path(__file__).resolve()),'--replay',str(root),'--group',group,'--key',token],
                   check=True,timeout=150)
    row = dict(key=token,parent=parent['key'],tool=tool,physical=data,receipts=receipts,
               replay=json.loads((folder/'replay.json').read_bytes()))
    check_branch(row,token,parent,tool)
    save(folder/'receipt.json',row)
    print('VERIFIED',tool,flush=True)
    return row


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    for name in ('replay','run','verify'):
        mode.add_argument('--'+name,type=Path)
    ap.add_argument('--group',choices=('dev','rest'))
    ap.add_argument('--key')
    ap.add_argument('--source',type=Path)
    args = ap.parse_args()
    if args.verify:
        raw = args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc = json.loads(raw)
        result = report(doc['group'],doc['branches'])
        need(encode(result)+b'\n' == raw,'recount mismatch')
        print(sha(raw),result['summary'])
    else:
        need(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'no GPU')
        rows, pin = inputs(args.group)
        inventory, jobs = schedule(rows)
        if args.replay:
            need(args.key in jobs,'unexpected replay')
            run_one(args.replay,args.group,args.key,*jobs[args.key])
        else:
            need(args.source is not None, 'no visual skills')
            root = args.run.resolve()
            root.mkdir(parents=True)
            need(configure(root) == prior()['stack'], 'simulator mismatch')
            save(root/'plan.json',dict(group=args.group,source=pin,inventory=inventory,keys=list(jobs)))
            branches = [run_one(root,args.group,k,*job,args.source) for k,job in jobs.items()]
            doc = report(args.group,branches)
            save(root/'release_forks.json',doc)
            print(doc['summary'])
