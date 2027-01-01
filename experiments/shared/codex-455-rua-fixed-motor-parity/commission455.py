"""Plan and verify a fixed motor. No CLI here starts a service, acquires a device or sends a request."""
import argparse
import json
import math
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OFT = HERE.parent/'codex-449-atlas-oft-transfer'
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT/'scripts'),str(OFT)]
import vla_diag_rua_motor_parity as motor
from vla_diag_pair_host import canonical, digest, need, read, save, sha, source
import external449 as ext

RESET = b'{"op":"reset"}\n'
BOUND = {'exports':'667eb4fbcc6049a9f4ee059eb1105c017967847ce737c3e53f5ad99946ec9ebf',
         'binary':'2424ebb55159d4e0a894b679ae5faad1b1315646e7f55d569ae3b7d14167dc7e',
         'staged':'a874247883dd9da4641bd5659a5518a0e5d817f6725f1ecb54c6bff90ec0bc6a',
         'snapshot_readback':'fc9017feae9f35b3c1f93b8619074e3ace43a4addaccd759536feefbc8c97751',
         'imports':'14b33265ba9394e89272d82a564a75a66cc2274fd8208d4e8aa8e3d131fba99c',
         'dynamic':'9312592974f5699be220b0e76483de163dc391073f2fb3b7d67daca256964f9e'}


def design():
    frozen = {name:read(OFT/(name+'.json')) for name in BOUND}
    need({k:digest(v) for k,v in frozen.items()}==BOUND,'unverified source or environment')
    actor = frozen['exports']['identity']
    need(actor==dict(policy=ext.INTERFACE['revision'],adapter=source(OFT/'external449.py'),reset_seed=60500)
         and ext.INTERFACE['horizon']==8 and ext.core.STATS==frozen['dynamic']['stats_key'],'changed actor')
    profile = dict(actor=actor,device='cuda:0',dtype='bfloat16',index=frozen['staged']['installed']['identity'],
                   normalization=ext.core.STATS,python=frozen['imports']['python'],fork=frozen['imports']['fork'])
    plan = motor.plan(digest(profile),8)
    need(len(plan['blocks'])==35 and plan['ticks']==280,'unexpected panel')
    # The issuing key cannot change with the host, parser, store, grouping, code spelling, or role schedule.
    keys = [digest([actor,row['typed']]) for row in plan['blocks']]
    need(len(set(keys))==35,'repeated typed request')
    files = [ROOT/'scripts'/name for name in ('vla_diag_worker.py','vla_diag_rua_motor_parity.py',
             'vla_diag_rua_native_codec.py','vla_diag_rua_native_window.py','vla_diag_rua_preflight.py',
             'vla_diag_pair_runtime.py','vla_diag_pair_worker.py','vla_diag_rua_deadline.py','vla_diag_rua_hybrid.py')]
    files.extend([HERE/'replay455.py',HERE/'commission455.py',OFT/'external449.py',OFT/'imports449.py',
                  OFT/'stage449.py',OFT/'binary449.py',OFT/'dynamic449.py'])
    return dict(plan=plan,pin=digest(plan),profile=profile,keys=keys,receipts=BOUND,
                sources={p.relative_to(ROOT).as_posix():source(p) for p in files},warmup=0,issued_by_planner=0)


def service_id(spec):
    return digest(['fixed-native-motor',spec['profile']['actor'],spec['keys']])


def check_service(spec,raw):
    handshake = json.loads(raw)
    need(handshake==dict(interface=ext.INTERFACE,file_sha256=spec['profile']['actor']['adapter']) and
         raw==json.dumps(handshake,allow_nan=False).encode()+b'\n','unverified native worker')


def outstanding(root,spec):
    need(root.is_absolute() and root.resolve(strict=True)==root and root.is_dir() and not root.is_relative_to(ROOT)
         and not os.path.lexists(root/'STOP'),'invalid organizer store or STOP')
    for key in [service_id(spec),*spec['keys']]:
        need(not os.path.lexists(root/key),'service or packet already reserved')


def write(path,blob):
    with path.open('xb') as out:
        need(out.write(blob)==len(blob),'short evidence write')
        out.flush()
        os.fsync(out.fileno())


def reserve(root,spec,approved):
    # Called by a separate organizer AFTER independent host, lease and approval checks and BEFORE service start.
    need(digest(spec)==approved and canonical(spec)==canonical(design()),'unapproved release')
    outstanding(root,spec)
    folder = root/service_id(spec)
    folder.mkdir(mode=0o700)
    write(folder/'launch.spent',approved.encode('ascii'))
    return folder


def response(raw,row):
    need(type(raw) is bytes and 0<len(raw)<=65536,'bad worker framing')
    value = json.loads(raw)
    need(type(value) is dict and set(value)=={'chunk','ms'} and type(value['ms']) in (int,float)
         and 0<value['ms']<120000 and math.isfinite(value['ms']) and
         raw==json.dumps(value,allow_nan=False).encode()+b'\n','noncanonical or invalid worker reply')
    chunk = value['chunk']
    # Apply exactly the same lossless full-block check as the offline replayer, before accepting another input.
    one = dict(width=8,blocks=[dict(row,t=0)])
    motor.verify(one,dict(pin=digest(one),blocks=[dict(t=0,packet=row['packet'],chunk=chunk)]))
    return dict(t=row['t'],packet=row['packet'],chunk=chunk)


def exchange_once(root,spec,approved,handshake,guard,exchange):
    """Organizer-only callback for one pre-reserved service. Never resume a partial run."""
    folder = root/service_id(spec)
    need(approved==digest(spec) and canonical(spec)==canonical(design()) and
         folder.resolve(strict=True)==folder and (folder/'launch.spent').read_bytes()==approved.encode('ascii')
         and {p.name for p in folder.iterdir()}=={'launch.spent'},'not a pristine reserved service')
    guard()
    check_service(spec,handshake)
    write(folder/'handshake',handshake)
    need(not os.path.lexists(root/'STOP'),'stopped')
    write(folder/'reset.spent',RESET)
    raw = exchange(RESET)
    write(folder/'reset.reply',raw)
    need(raw==b'{"reset": true}\n','reset rejected')
    for key,row in zip(spec['keys'],spec['plan']['blocks'],strict=True):
        guard()
        blob,typed = motor.packet(row['t'])
        need(not os.path.lexists(root/'STOP') and sha(blob)==row['packet'] and typed==row['typed'],'changed input or STOP')
        sub = root/key
        sub.mkdir(mode=0o700)
        write(sub/'request.spent',blob)
        raw = exchange(blob)
        write(sub/'reply',raw)
        response(raw,row)
    guard()
    return inspect(root,spec,approved)


def inspect(root,spec,approved):
    folder = root/service_id(spec)
    need(approved==digest(spec) and canonical(design())==canonical(spec) and root.resolve(strict=True)==root and
         folder.resolve(strict=True)==folder and (folder/'launch.spent').read_bytes()==approved.encode('ascii'),
         'wrong release or service')
    check_service(spec,(folder/'handshake').read_bytes())
    need((folder/'reset.spent').read_bytes()==RESET and (folder/'reset.reply').read_bytes()==b'{"reset": true}\n',
         'bad reset receipt')
    blocks = []
    for key,row in zip(spec['keys'],spec['plan']['blocks'],strict=True):
        sub = root/key
        need(sub.resolve(strict=True)==sub and {f.name for f in sub.iterdir()}=={'request.spent','reply'} and
             (sub/'request.spent').read_bytes()==motor.packet(row['t'])[0],'missing or changed packet')
        blocks.append(response((sub/'reply').read_bytes(),row))
    answers = dict(pin=spec['pin'],blocks=blocks)
    motor.verify(spec['plan'],answers)
    return answers


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write',action='store_true',help='create a public plan only, never overwrite')
    args = cli.parse_args()
    spec = design()
    path = HERE/'commission.json'
    if args.write:
        save(path,spec)
    need(canonical(spec)==canonical(read(path)),'committed plan drift')
    print('release',digest(spec),'ledger pin',spec['pin'],'input count',len(spec['keys']),'issued',0)
