"""Audit matched, non-restarted runs. Raw histories and weight files stay with the runner."""
import math
from statistics import mean

import protocol152 as p
from protocol152 import require

GATES = 'ffa92940ed59ba26f280cc55a732b2405a66018079a5fc6a9ddd72aa27a6dd42'


def gates():
    docs = p.read(p.HERE/'gates.json')
    require(len(docs)==3 and p.digest(docs)==GATES,'changed zero-step commitment')
    pins = {}
    for held,doc in enumerate(docs):
        p.verify_gate(doc,held)
        for key,value in doc['token_pins'].items():
            require(pins.setdefault(key,value)==value,'language encoding drift between arms')
    require(set(pins)==set(p.DEV) and len(set(pins.values()))==3,'token collision')
    return docs


# Executing host recomputed rate(i) bit-exactly at all steps. libm cos is not bit-portable.
EXECUTED_RATES = '34725fc0be5e7972dbb739fe13771b1ac6499d67d9ca92a013db289f36529226'


def history(rows,doc):
    require(len(rows)==p.STEPS and p.digest(rows)==doc['history_digest'],'changed training history')
    require(p.digest([r[3] for r in rows])==EXECUTED_RATES,'unexpected executed rates')
    for i,(step,loss,norm,rate) in enumerate(rows,1):
        require(i==step and abs(rate-p.rate(i))<=4*math.ulp(p.rate(i)) and p.numbers([loss,norm],2) and norm>0,'invalid step')


def verify(docs):
    checks = gates()
    require(len(docs)==3,'require all rotations')
    summaries = []
    for held,r in enumerate(docs):
        proof = p.verify_training(r,held,checks[held])
        start,end = (mean(r[k]) for k in ('initial_fit','final_fit'))
        summaries.append(dict(held=p.DEV[held],receipt=proof,initial=start,final=end,loss_lower=end<start,
                              positions=p.N,camera_pairs=len(r['views']),snapshot=r['snapshot']))
    for k,n in (('noise',1),('snapshot',3),('history_digest',3)):
        require(len({r[k] for r in docs})==n,'mismatch: '+k)
    require(len({p.digest([t for _,t in p.positions(h)]) for h in range(3)})==1,'offsets not matched')
    return summaries
