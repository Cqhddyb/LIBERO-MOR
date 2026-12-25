"""AT08l / AT08n / AT08r. Synthetic, isolated reset and four-channel check; no task bank or simulator."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re

import numpy as np

from bank_audit import HERE, encode, need, sha
from native_reset import save
from agent_worker import reserve
import tbd_external as adapter
from vla_diag_atlas_session import policy_worker
from vla_diag import encode as packet,contract

PROTOCOL = 'AT08l-tbd-wire-gate-v1'
ENTRY = HERE/'tbd_external.py'
ADAPTER = 'c5fd15b77ef0df0c3f1da74ebea8734ea8b160d43daedbbeee0d370cb427412d'
TESTS = ('base','reset','proprio','wrist','language','external')


def inputs(tag):
    need(tag in TESTS,'unexpected wire variant')
    y,x = np.indices((256,256),dtype=np.uint8)
    frame = np.stack([x,y,x^y],axis=-1)
    return dict(instruction='put the chocolate pudding '+('in the basket' if tag=='language' else 'on the plate'),
                robot0_eef_pos=np.array([.19 if tag=='proprio' else -.19,.08,.95],np.float32),
                robot0_eef_quat=np.array([1,0,0,0],np.float32),
                robot0_gripper_qpos=np.array([.03,-.03],np.float32),
                robot0_eye_in_hand_image=frame.copy() if tag=='wrist' else 255-frame,
                agentview_image=255-frame if tag=='external' else frame.copy())


@dataclass(frozen=True)
class Profile:
    protocol: str
    entry: Path
    adapter_sha: str


DEFAULT = Profile(PROTOCOL, ENTRY, ADAPTER)
ORIGINAL = Profile('AT08n-tbd-original-runtime-gate-v1', HERE/'tbd_original.py',
                   'bc63871494707185d17218364dc0a9588d6285ff35e50a5b0963e6c0db1ee577')


NATIVE = Profile('AT08r-tbd-native54-wire-v1', HERE/'tbd_native.py',
                 'a70506da288aeff958a6acb9dec28714d69fc8ef9a6cc8e1e432affe23324fab')


def module(profile):
    need(profile in (DEFAULT,ORIGINAL,NATIVE),'unknown profile')
    if profile == NATIVE:
        import tbd_native
        need(sha(ORIGINAL.entry.read_bytes().replace(b'\r\n',b'\n'))==ORIGINAL.adapter_sha,'loader drift')
        return tbd_native
    if profile == ORIGINAL:
        import tbd_original
        return tbd_original
    return adapter


def identity(profile=DEFAULT):
    impl = module(profile)
    impl.check_files()
    need(impl.INTERFACE==adapter.INTERFACE and impl.SEED==adapter.SEED,'interface drift')
    need(sha(profile.entry.read_bytes().replace(b'\r\n',b'\n'))==profile.adapter_sha,'implementation drift')
    return profile.adapter_sha


def handshake(info,raw,profile=DEFAULT):
    identity(profile)
    need(sha(raw.replace(b'\r\n',b'\n'))==profile.adapter_sha,'changed implementation')
    need(info==dict(interface=adapter.INTERFACE,file_sha256=sha(raw)),'handshake drift')


def report(rows,profile=DEFAULT):
    spec = contract(adapter.INTERFACE)
    need(len(rows)==6,'missing intervention')
    for tag,r in zip(TESTS,rows,strict=True):
        need(set(r)=={'tag','query','chunk','min','max'} and tag==r['tag'] and
             r['query']==sha(packet(inputs(tag),spec)) and re.fullmatch('[a-f0-9]{64}',r['chunk']) and
             all(type(r[k]) is float for k in ('min','max')) and -1<=r['min']<=r['max']<=1,'invalid probe')
    need({k:rows[0][k] for k in ('query','chunk','min','max')}==
         {k:rows[1][k] for k in ('query','chunk','min','max')},'reset drift')
    need(all(r['chunk']!=rows[0]['chunk'] for r in rows[2:]),'unresponsive channel')
    doc = dict(protocol=profile.protocol,adapter=identity(profile),interface=adapter.INTERFACE,seed=adapter.SEED,
               synthetic_calls=6,physical_trials=0,rows=rows)
    if profile != DEFAULT:
        impl = module(profile)
        doc.update(runtime=impl.RUNTIME.copy(),conversion=impl.BASE,
                   backbone=adapter.BACKBONE, native_chunk=16, diffusion_steps=2)
    return doc


def run(root,gpu,python,deps,profile=DEFAULT):
    root.mkdir(parents=True)
    save(root/'lock.json',dict(adapter=identity(profile),tests=TESTS))
    rows = []
    with reserve(gpu):
        os.environ['ATLAS_POLICY_DEVICE'] = os.environ['CUDA_VISIBLE_DEVICES']
        os.environ['CUDA_VISIBLE_DEVICES'] = ''
        with policy_worker(profile.entry,python,deps) as client:
            handshake(client.info,profile.entry.read_bytes(),profile)
            for tag in TESTS:
                obs = inputs(tag)
                client.reset()
                chunk,_ = client.predict(obs)
                row = dict(tag=tag,query=sha(packet(obs,client.spec)),chunk=sha(chunk.astype('<f4').tobytes()),
                           min=float(chunk.min()),max=float(chunk.max()))
                rows.append(row)
                save(root/(tag+'.json'),row)
                print(tag,flush=True)
    result = report(rows,profile)
    save(root/'tbd_gate.json',result)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--verify',type=Path)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies')
    runtime = ap.add_mutually_exclusive_group()
    runtime.add_argument('--native',action='store_true',help='Use AT08r on native Transformers 5.4.0')
    runtime.add_argument('--original',action='store_true',help='Use the locked AT08n profile; no automatic fallback')
    args = ap.parse_args()
    profile = NATIVE if args.native else ORIGINAL if args.original else DEFAULT
    if args.verify:
        raw = args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc = report(json.loads(raw)['rows'],profile)
        need(encode(doc)+b'\n'==raw,'altered gate')
        print(sha(raw),doc['synthetic_calls'])
    else:
        run(args.run.resolve(),args.gpu,args.worker_python,args.dependencies,profile)
