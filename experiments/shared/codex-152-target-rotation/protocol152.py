"""Frozen sampling plan and public evidence checks. No weight loading."""
from __future__ import annotations

from collections import Counter
import math
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'codex-151-stage-target-holdout'),str(HERE.parents[2]/'scripts')]
import inventory151 as pool
from rebuild151 import DEV, LAYOUTS, PAIRS, corpus, digest, encode, evidence, read, require
import factor_model as net
from factor_data import write
from factor_spec import request, MICRO, ACCUM, CHUNK
from factor_train import control_ids

VERSION = 'smol-stage-target-rotation-v1'
SEED = 61521
FIT_SEED = 60705
STEPS = 300
N = STEPS*MICRO*ACCUM
INVENTORY = '3cd207165c77bb5481e05b444471899f8219ad8f733511a5ccc9b808ae066edf'
ARM_PINS = (
    '5c6d44874f2b1f252c5e8bc2f22dd5afb4013c531f5a2be21fb1686a5fded2f6',
    'db3fb5feec478074c48fe6f6fd367db3d8a84bcc3111f9f5dfc6690858e19ecb',
    'cc2bbd51e6b6e821d90b11e1c8f53a900f5eb8515035b74ed4b17a60ea396896',
)
CAMERAS = ('observation.images.camera1','observation.images.camera2')


def rate(step):
    require(type(step) is int and 1<=step<=STEPS,'step outside budget')
    if step<=30:
        return 2e-6*step/30
    return 2e-7+9e-7*(1+math.cos(math.pi*(step-30)/(STEPS-30)))


def positions(held):
    """Shared time for each group of four: two distinct targets by two layouts."""
    keys = pool.selected(held)
    strata = [[i for i,k in enumerate(keys) if corpus.target_id(k)==target and k[2]==layout]
              for target in range(3) if target!=held for layout in LAYOUTS]
    require(len(strata)==4 and all(len(v)==20 for v in strata),'bad allocation')
    rng = random.Random(SEED)
    blocks = []
    for indices in zip(*strata,strict=True):
        offsets = [0]+rng.sample(range(1,corpus.HORIZON),59)
        rng.shuffle(offsets)
        blocks.append((indices,offsets))
    stream = []
    for t in range(60):
        rng.shuffle(blocks)
        for indices,offsets in blocks:
            stream.extend([i,offsets[t]] for i in indices)
    require(len(stream)==N==len(set(map(tuple,stream))) and Counter(x[0] for x in stream)==
            {i:60 for i in range(80)} and sorted(i for i,u in stream if u==0)==list(range(80)),
            'dropped or repeated example')
    return stream


def controls(held):
    selected = pool.selected(held)
    old = corpus.assignments('D1')
    ids = [selected.index(old[i]) for i,_ in control_ids(old) if old[i] in selected]
    require(len(set(ids))==len(ids)==8,'training fit roster')
    return [[i,0] for i in ids]


def identity(held):
    keys = pool.selected(held)
    return dict(version=VERSION,held=held,target=DEV[held],seed=SEED,inventory=INVENTORY,arm_keys=digest(keys),
                base=net.BACKBONE['model.safetensors'],schedule=digest(positions(held)),fit=controls(held),
                steps=STEPS,micro=MICRO,accum=ACCUM,chunk=CHUNK,lr='warm30-2e-6-cos-2e-7',fit_seed=FIT_SEED)


def build(held):
    require(digest(pool.check())==INVENTORY,'unverified inputs')
    rows = []
    for k in pool.selected(held):
        receipt,rgb,_,_ = evidence()[k]
        rows.append(dict(key=list(k),files=receipt['files'],first=rgb[1:3],instruction=request(k)))
    return dict(identity=identity(held),samples=rows)


def spec(held):
    # Optimizer only reads this arm's input manifest; no scores, pixels or validation examples.
    q = read(HERE/f'arm{held}.json')
    require(digest(q)==ARM_PINS[held] and q['identity']==identity(held),'changed assignment')
    keys = pool.selected(held)
    require([tuple(x['key']) for x in q['samples']]==keys and
            all(x['instruction']==request(k) and corpus.target_id(k)!=held for k,x in zip(keys,q['samples'],strict=True)),
            'held target contamination')
    return q


def gate_batch(held):
    return [[i,0] for i,_ in positions(held)[:MICRO]]


def expected_views(held,stream):
    rows = spec(held)['samples']
    return [[j,*rows[i]['first']] for j,(i,t) in enumerate(stream) if t==0]


def pins_ok(x):
    return isinstance(x,str) and len(x)==64 and len(set(x))>1 and set(x)<=set('0123456789abcdef')


def numbers(values,n):
    return type(values) is list and len(values)==n and all(type(x) is float and 0<=x<math.inf for x in values)


def verify_gate(g,held):
    need = {'identity','inputs','checks','views','updates','loss','norm','token_pins'}
    require(set(g)==need and g['identity']==identity(held) and g['inputs']==ARM_PINS[held] and
            g['checks']==gate_batch(held) and g['views']==expected_views(held,g['checks']) and g['updates']==0
            and numbers([g['loss'],g['norm']],2) and g['norm']>0,'failed no-update gate')
    p = g['token_pins']
    require(set(p)==set(DEV)-{DEV[held]} and len(set(p.values()))==2 and all(map(pins_ok,p.values())),
            'unexpected training language')
    return digest(g)


def verify_training(result,held,gate):
    require(set(result)==set('identity inputs gate schedule updates noise snapshot initial_fit final_fit views '
            'token_pins history_digest'.split()),'unexpected training record')
    require(result['gate']==verify_gate(gate,held) and result['inputs']==ARM_PINS[held] and
            result['identity']==identity(held) and result['token_pins']==gate['token_pins'] and
            result['schedule']==digest(positions(held)) and result['updates']==STEPS and
            result['views']==expected_views(held,positions(held)),'unbound or incomplete sampling')
    require(numbers(result['initial_fit'],8) and numbers(result['final_fit'],8) and
            all(pins_ok(result[k]) for k in ('snapshot','noise','history_digest')) and
            result['snapshot']!=net.BACKBONE['model.safetensors'],'bad weights or fit')
    return digest(result)
