"""Check a native reset, both camera paths and the exact first-request bytes without a model."""
import argparse
import gc
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
SCRIPTS = SHARED.parents[1]/'scripts'
sys.path[:0] = [str(HERE),str(SCRIPTS),str(SHARED/'codex-236-atlas-native-start-kit'),
                str(SHARED/'codex-257-atlas-policy-entry'),str(SHARED/'codex-031-atlas'),
                str(SHARED/'vla-diag-four-suite-core-probes')]
import verify_native as gate
from verify_native import need, digest, encode, load

ENTRY = '39e887f50f59202e4f038256d5249090170d1110ee2fb87ffd42ad26d685f1d0'
LAYER = '368811b27cd9bef081887013aba5956383a1d57376b137f0cf18c243cf2f147b'
PROFILE = dict(kind='native-first-packet-parity-v1',entry=ENTRY,runtime=LAYER,device='RTX 4090',driver='595.84',
               reset_steps=30,positions=12,views=list(gate.CAMERAS),proprio=False,policy_calls=0)
FIELDS = tuple(k+'_image' for k in gate.CAMERAS)


def pin(doc):
    return digest(encode(doc))


def plan(roster):
    preview = load((HERE/'entry.json').read_bytes())
    need(pin(preview) == ENTRY and len(roster)==12 and list(roster)==[j['request'] for j in preview['jobs']],
         'not the original twelve directions')
    adapter = (SCRIPTS/'vla_diag_pi05_chunk.py').read_bytes().replace(b'\r\n',b'\n')
    need(digest(adapter)==preview['identity']['adapter'], 'adapter mismatch')
    return dict(PROFILE,kit=preview['pilot'],requests=list(roster))


def header(text):
    return json.dumps(dict(op='predict',state=dict(instruction=text),views=list(FIELDS))).encode()+b'\n'


def make_packet(raw, text):
    # This is the real vla_diag client encoder. No model or evaluator side-channel is involved.
    import vla_diag as client
    import vla_diag_pi05_chunk as pi
    from camera257 import view_hash
    spec = client.contract(pi.INTERFACE)
    need(tuple(spec['rgb_views']) == FIELDS and not spec['uses_proprio'] and spec['uses_language'], 'input contract')
    obs = {k:raw[k] for k in FIELDS}
    rgb = {c:view_hash(obs[k]) for c,k in zip(gate.CAMERAS,FIELDS,strict=True)}
    packet = client.encode(dict(obs,instruction=text),spec)
    start = header(text)
    need(packet == start+b''.join(obs[k].tobytes() for k in FIELDS), 'wire bytes changed')
    return dict(header=digest(start), length=len(packet), rgb=rgb, packet=digest(packet))


def verify_one(record, row):
    task = record['task']
    need(set(row)=={'request','actual','before','first','after_state','stable','predicates'} and
         row['request']==task['request_id'] and row['stable'] is True and
         row['predicates']==task['predicates'], 'changed task or reset')
    prompt = gate.admit(record,row['actual'])
    p = row['first']
    start = header(prompt)
    need(set(p)=={'packet','header','rgb','length'} and type(p['length']) is int and
         p['length']==len(start)+2*256*256*3 and p['header']==digest(start) and
         p['rgb']==record['expected']['rgb'] and type(p['packet']) is str and re.fullmatch('[a-f0-9]{64}',p['packet'])
         and pin(row['before'])==pin(p) and row['after_state']==row['actual']['end'], 'different cached packet or state')


def report(roster, rows):
    ticket = plan(roster)
    need(type(rows) is list and len(rows)==12,'incomplete observations')
    for record,row in zip(roster.values(),rows,strict=True):
        verify_one(record,row)
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        need(a['actual']['rgb']==b['actual']['rgb'] and a['actual']['trace']==b['actual']['trace'] and
             a['first']['header']!=b['first']['header'] and a['first']['packet']!=b['first']['packet'],
             'not a paired first input')
    need(len({v['first']['packet'] for v in rows})==12,'packet collision')
    return dict(plan=pin(ticket),ledger=pin(rows),positions=12,opposite_pairs=6,reset_ticks=360,raw_views=24,
                cache_matches=12,wire_matches=12,policy_calls=0,policy_episodes=0,score=None)


def collect(kit, i, record, egl):
    import numpy as np
    import native_reset as reset
    from auditable_verifier import make_deterministic_env
    import camera257 as camera
    task = record['task']
    path = kit/f'{i:04d}'/'episode.bddl'
    seed = task['seed']
    reset.seed(seed)
    env = make_deterministic_env(str(path),gpu_id=egl,use_camera=True)
    try:
        state = reset.observe(env,camera.cpu.resolve(record),seed)
        need(env.sim.model._model.vis.quality.offsamples==0,'wrong sampling')
        # Read the native observation cache, never force an update or substitute a render for it.
        before = make_packet(env.env._get_observations(),task['instruction'])
        raw = {v:camera.view_hash(env.sim.render(width=256,height=256,camera_name=v)) for v in gate.CAMERAS}
        first = make_packet(env.env._get_observations(),task['instruction'])
        after = digest(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())
        actual = dict(bddl=digest(path.read_bytes()),seed=seed,trace=state['trace'],end=state['end'],rgb=raw)
        return dict(request=task['request_id'],actual=actual,before=before,first=first,after_state=after,
                    stable=bool(reset.passed(state)),predicates=env.env.parsed_problem['goal_state'])
    finally:
        env.close()


def measure(args):
    import camera257 as camera
    import native_reset as reset
    from reset257 import write
    roster = camera.locked(args.kit)
    release = plan(roster)
    out = args.out
    need(args.plan==pin(release) and out.is_absolute() and out.resolve()==out and not out.exists() and
         not out.is_symlink() and os.environ['CUDA_VISIBLE_DEVICES']=='' and not os.environ.get('LIBGL_ALWAYS_SOFTWARE')
         and not {'jax','torch','libero','mujoco','robosuite'} & set(sys.modules), 'invalid single-use host')
    out.mkdir(mode=0o700)
    write(out/'attempt.json',release)
    need(reset.configure(out)==camera.cpu.STACK,'wrong stack')
    rows = []
    with camera.exclusive_device(args.gpu) as egl:
        device = subprocess.check_output(['nvidia-smi','-i',str(args.gpu),'--query-gpu=name,driver_version,memory.total',
                                          '--format=csv,noheader,nounits'],text=True,timeout=12).strip().split(', ')
        need(os.environ['ATLAS_POLICY_DEVICE']==args.device and device[:2]==['NVIDIA GeForce RTX 4090',PROFILE['driver']]
             and 23500<int(device[2])<25000,'wrong rendering profile')
        for i,record in enumerate(roster.values()):
            camera.visible(args.gpu,set())
            write(out/f'{i:04d}.lock',dict(request=record['task']['request_id']))
            row = collect(args.kit,i,record,egl)
            write(out/f'{i:04d}.json',row)
            verify_one(record,row)
            rows.append(row)
            gc.collect()
            camera.visible(args.gpu,set())
            print('matched',i,flush=True)
    need(not {'jax','torch'} & set(sys.modules),'model dependency in renderer')
    card = report(roster,rows)
    write(out/'rows.json',rows)
    write(out/'complete.json',card)
    return card


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode',required=True)
    modes.add_parser('plan')
    rd = modes.add_parser('read')
    rd.add_argument('rows',type=Path)
    for tag in ('inspect','measure'):
        c = modes.add_parser(tag)
        c.add_argument('--kit',required=True,type=Path)
    c.add_argument('--plan',required=True)
    c.add_argument('--out',required=True,type=Path)
    c.add_argument('--gpu',required=True,type=int)
    c.add_argument('--device',required=True)
    a = parser.parse_args()
    if a.mode in ('plan','read'):
        import vla_diag_atlas_entry as entries
        records = entries.inventory('pilot')
        print(pin(plan(records)) if a.mode=='plan' else encode(report(records,load(a.rows.read_bytes()))).decode())
    elif a.mode=='inspect':
        import camera257
        print(pin(plan(camera257.locked(a.kit))))
    else:
        print(encode(measure(a)).decode())
