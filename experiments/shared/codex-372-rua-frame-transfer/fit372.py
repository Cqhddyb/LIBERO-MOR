"""Fit from 32 development starts only. No retained test commands or old motor heads."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PREV = HERE.parent/'codex-369-rua-alignment-authority'
sys.path[:0] = [str(ROOT/'scripts'), str(PREV)]
import vla_diag_rua_execution_probe as fault
import fit369 as env
from fit369 import file_sha, label, need, pin, read, save, sha, source, task, valid

TRAIN = tuple(i for offset in (0,72) for i in range(offset,offset+24) if not 8 <= i-offset < 16)
TEST = tuple(i for i in (*range(8,16),*range(80,88)) if i != 10)
PHASES = {'pilot':(8,80), 'tail':tuple(i for i in TEST if i not in (8,80))}
BANKS = ('first','second','pooled')
SPAN = 28 * task.TICKS
VERSION = 'alignment-frame-conditioned-v1'


def scope():
    docs = source()
    groups = [[] for _ in range(16)]
    train_pairs, test_pairs = set(),set()
    for i in TRAIN+TEST:
        job = task.generate(i,0)[0]
        (train_pairs if i in TRAIN else test_pairs).add(tuple(job['items'][:2]))
    for i in TRAIN:
        for j in (0,1):
            groups[label(i,j)].append([i,j,docs[i]['arms'][j]['motion']['commands']])
    need(len(TRAIN)==32 and len(TEST)==15 and not set(TRAIN)&set(TEST) and
         len(train_pairs)==4 and len(test_pairs)==2 and not train_pairs&test_pairs and
         all(len(g)==4 and [i>=72 for i,_,_ in g]==[False,False,True,True] for g in groups),'split drift')
    files = [Path(__file__),Path(fault.__file__),PREV/'policy369.py',PREV/'fit369.py',env.PREV/'tail367.py',
             ROOT/'libero/libero/envs/robots/mounted_panda.py']
    return dict(version=VERSION,train=list(TRAIN),test=list(TEST),phases={k:list(v) for k,v in PHASES.items()},
                groups=groups,ledger=env.LEDGER,modes=list(fault.MODES),parent=env.old.PLAN,
                sources={p.relative_to(ROOT).as_posix():file_sha(p) for p in files})


def eef(raw):
    xyz = raw['robot0_eef_pos']
    need(xyz.shape==(3,),'bad eef position')
    return round(float(xyz[0])*1e6)


def centres(x):
    need(type(x) is list and len(x)==32 and all(type(v) is int and abs(v)<3000000 for v in x),
         'bad training sensor samples')
    a,b = x[:16],x[16:]
    need(max(a)<min(b) or max(b)<min(a),'overlapping development calibration ranges')
    return [sum(a)/16,sum(b)/16]


def route(x,means):
    if x is None:
        return 2
    need(type(x) is int and len(means)==2,'bad input')
    return int(abs(x-means[1])<abs(x-means[0]))


def train(base,i,j,digest):
    need(i in TRAIN and j in (0,1),'not a 372 training example')
    return env.demo(base,i,j,digest)


def coefficients(base,spec):
    import numpy as np
    rows = []
    for g in spec['groups']:
        tapes = [train(base,*row) for row in g]
        rows.append([np.mean(items,axis=0,dtype=np.float64).astype('<f4') for items in
                     (tapes[:2],tapes[2:],tapes)])
    return np.stack(rows).tobytes()


def select(bank,slot,b):
    need(type(bank) is bytes and len(bank)==16*3*SPAN and type(slot) is int and 0<=slot<16 and
         type(b) is int and b in range(3),'bad coefficient lookup')
    start = (3*slot+b)*SPAN
    return bank[start:start+SPAN]


def write_tape(p,mode):
    return b''.join(fault.apply(mode,t,p[t*28:t*28+28]) for t in range(task.TICKS))


def commitments(bank):
    stamps = []
    for slot in range(16):
        for b in range(3):
            p = select(bank,slot,b)
            u = write_tape(p,'attenuated')
            need(write_tape(p,'calibrated')==write_tape(p,'missing_x')==p and
                 write_tape(p,'combined')==u and fault.check('calibrated',p,p)==[], 's=0 or mode drift')
            ticks = fault.check('attenuated',p,u)
            need(ticks and ticks[0]==fault.START and ticks[-1]==fault.END-1,'inactive gain')
            stamps.append(dict(slot=slot,bank=b,proposal=sha(p),attenuated=sha(u),changes=ticks))
    return stamps


def validate(spec,result):
    need(result['scope']==pin(spec) and valid(result['coefficients']) and centres(result['x_um'])==result['means']
         and len(result['heads'])==48,'changed fit')
    hashes = set()
    for n,h in enumerate(result['heads']):
        changes = h['changes']
        need(h['slot']==n//3 and h['bank']==n%3 and valid(h['proposal']) and valid(h['attenuated']) and
             changes and changes==sorted(set(changes)) and all(type(t) is int for t in changes) and
             changes[0]==90 and changes[-1]==189,'changed coefficient commitment')
        hashes.update((h['proposal'],h['attenuated']))
    need(len(hashes)==96,'duplicate templates')
    for i in TEST:
        need(not hashes.intersection(r['motion']['commands'] for r in source()[i]['arms']),
             'overlap with a qualification control')
    return result


def fit_root(base,spec):
    return base/('MOR-372-fit-'+pin(spec)[:12])


def check_scope():
    spec = scope()
    need(spec==read(HERE/'scope.json'),'source or sample drift')
    return spec


def fit(base):
    spec = check_scope()
    need(base.is_dir() and not base.is_relative_to(ROOT) and not (HERE/'fit.json').exists(),'closed')
    directory = fit_root(base,spec)
    directory.mkdir(exist_ok=False)
    save(directory/'reserved.json',spec)
    env.initialize(directory)
    bank = coefficients(base,spec)
    stamps = commitments(bank)
    with (directory/'heads.bin').open('xb') as out:
        out.write(bank)
    samples = []
    for i in TRAIN:
        unit = directory/str(i)
        unit.mkdir()
        save(unit/'issued.spent',[pin(spec),i])
        with env.scene(unit,i,0) as (_,_,start,raw):
            samples.append(eef(raw))
            save(unit/'sensor.json',dict(start=pin(start),x_um=samples[-1]))
        print('development',i,samples[-1],flush=True)
    result = dict(scope=pin(spec),coefficients=sha(bank),heads=stamps,x_um=samples,means=centres(samples))
    validate(check_scope(),result)
    save(directory/'complete.json',result)
    publish(base)


def publish(base):
    spec = check_scope()
    directory = fit_root(base,spec)
    need(read(directory/'reserved.json')==spec,'wrong reservation')
    result = validate(spec,read(directory/'complete.json'))
    bank = (directory/'heads.bin').read_bytes()
    need(sha(bank)==result['coefficients'] and commitments(bank)==result['heads'],'private heads changed')
    for i,x in zip(TRAIN,result['x_um'],strict=True):
        unit = directory/str(i)
        need(read(unit/'issued.spent')==[pin(spec),i] and read(unit/'sensor.json')==
             dict(start=pin(source()[i]['screens'][0]['start']),x_um=x),'unverified calibration')
    save(HERE/'fit.json',result)
    print('fit',pin(result),result['means'])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--fit',type=Path)
    args = p.parse_args()
    if args.freeze:
        save(HERE/'scope.json',scope())
        print(pin(check_scope()))
    elif args.fit:
        fit(args.fit.resolve())
    else:
        print(pin(validate(check_scope(),read(HERE/'fit.json'))))
