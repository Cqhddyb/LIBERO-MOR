"""Rebuild the specific six-run host-only control, including the never-applied reply."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua_parallel_check as parallel
from vla_diag_rua_parallel_check import oc, pin, require, one, load
import readbacks333 as rb
from reset333 import read, save, encode
import vla_diag_atlas as bank

LABELS = ('130p','132p','230p')


def proposals(i, digest):
    """Independent scalar reconstruction of the two [10,7] blocks as byte commitments."""
    data = bytes.fromhex(digest)
    skill = i%4 in (0,2,3)
    sent, echo = [], []
    for j in range(10):
        sign = 1 if j<5 else -1
        a = [sign*(i+5)/1024, sign*(1 if skill else -1)/64] + [0.]*4 + [-1.]
        b = [v/8192 for v in data[4*j:4*j+4]] if j<8 else [0.]*4
        sent.append(sha256(struct.pack('<7f',*a)).hexdigest())
        echo.append(sha256(struct.pack('<7f',*b,0.,0.,-1.)).hexdigest())
    return dict(upper=echo if skill else sent,skill=sent if skill else echo,applied=sent,
                delegate=skill,writer='skill' if skill else 'direct')


def plan():
    originals = rb.plan()
    require(pin(originals)=='096365be9a5660cd1fba63fb8581748dd13704c40b1141f9d4c699703ab404d4', 'source drift')
    first = proposals(0,'00'*32)['applied'][0]
    require(first!=oc._fingerprints(rb.exercise())[0] and all(row['wire']['rows'][0]['applied'][0]!=first
            for s in (1,2) for row in load(rb.OLD/f'rejected-{s}.json.gz')['records']), 'reused first action')
    lanes = []
    for i,(label,seed) in enumerate(zip(LABELS,(100735412,156169923,34442964),strict=True)):
        task, ref = rb.anchors()[label]
        meta = bank.SCENES[task['scene']].compile(task['layout'],'ap')[0]
        require(task['seed']==seed and label==rb.LABELS[i], 'wrong fixture')
        lanes.append(dict(index=i,anchor=pin(ref),end=ref['reset']['end'],text=meta['instruction']))
    require(lanes[0]['text']==lanes[1]['text']!=lanes[2]['text'], 'unexpected language pair')
    files = [HERE/k for k in ('probe349.py','read349.py','collect349.py','audit349.py')]
    files += [rb.HERE/k for k in ('one_read333.py','open_worker333.py','open_pipes333.py','paired333.py')]
    files += [SCRIPTS/('vla_diag_rua_'+k+'.py') for k in ('parallel_check','deadline','hybrid','open_control')]
    files.extend([SCRIPTS/'vla_diag_atlas_rua.py', HERE.parent/'codex-022/bridge_v2.py'])
    code = {f.name:rb.digest(f) for f in files}
    roles = {role:pin([role,code['probe349.py'],code['open_worker333.py']]) for role in ('upper','skill')}
    return dict(schema=parallel.SCHEMA,**roles,arm='takeover',lanes=lanes,code=pin([pin(originals),code]))


def check_job(spec, job, run):
    parallel.check_run(spec,job,run)
    for i,q in enumerate(run['wire']['rows']):
        expected = proposals(i,q['packet'])
        require(encode(expected)==encode({k:q[k] for k in expected}), 'proposal or byte witness drift')
    require(len(run['wire']['grants'])==21,'unexpected grants')


def verify(doc,seal):
    spec = plan()
    require(encode(spec)==encode(read(HERE/'plan.json')), 'registered design changed')
    card = parallel.verify(spec,pin(spec),doc,seal)
    for job,r in zip(parallel.jobs(spec),doc['runs'],strict=True):
        check_job(spec,job,r)
    return card


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--freeze',action='store_true')
    cli.add_argument('--seal')
    args = cli.parse_args()
    spec = plan()
    if args.freeze:
        require(not args.seal,'freeze separately')
        save(HERE/'plan.json', spec)
    require(encode(spec)==encode(read(HERE/'plan.json')), 'changed design')
    print('plan',pin(spec),'jobs',pin(parallel.jobs(spec)))
    if args.seal:
        card = verify(load(HERE/'host.json.gz'),args.seal)
        require(encode(card)==encode(read(HERE/'card.json')), 'wrong report')
        print('card',pin(card),'equal & concurrent',card['matched'],card['timing'])
