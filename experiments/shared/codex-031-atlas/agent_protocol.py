"""AT09t. Bounded data-only protocol for an isolated local VLM; no physical labels."""
from __future__ import annotations

import base64
from hashlib import sha256
import json
import math
import re
import numpy as np

VERSION='atlas-rua-feedback-v1'
PIN='89644892e4d85e24eaac8bacfd4f463576704203'
OPTIONS=(('PUDDING','CHEESE'),('PLATE','BASKET'),('RETRY','RETRACT'),('DONE','FAILED'))
ORDER='Pick up the {item} and put it {where}.'
ORDERS=tuple(ORDER.format(item=item,where=where) for item in ('chocolate pudding','cream cheese')
             for where in ('on the plate','in the basket'))
UPDATES=('Keep the originally requested destination.',
         'Correction: use the other destination instead of the one originally requested.')
PROMPT='''You are operating a tabletop robot. The first current RGB image is from the front camera and the second is from the wrist. A tool call is a request, NOT evidence that it worked. Follow the original instruction unless superseded by the user update. The two possible destinations are the plate and the basket. The gripper opening is measured from 0 (closed) to 1 (fully open). Only answer the current question. Output exactly one allowed uppercase word, no punctuation or explanation.'''
QUESTIONS=(
 'Which package should be picked up? PUDDING for chocolate pudding or CHEESE for cream cheese.',
 'The pick tool has run. Where should the robot now attempt placement? PLATE or BASKET.',
 'The robot requested an opening above the destination. Inspect the real gripper now. If still holding the package, choose RETRY to open again and then lift away. If already released, choose RETRACT to lift away without changing the fingers.',
 'Inspect the final scene. Is the requested package released at the correct updated destination? DONE or FAILED.')


def require(ok,msg='invalid message'):
    if not ok: raise ValueError(msg)


def encode(value):
    return json.dumps(value,allow_nan=False,sort_keys=True,separators=(',',':')).encode()


def digest(data): return sha256(data).hexdigest()


def instructions_pin():
    return digest(encode([VERSION,PROMPT,QUESTIONS,OPTIONS,ORDERS,UPDATES]))


def text(meta):
    require(type(meta) is dict and set(meta)=={'stage','instruction','update','history','opening'})
    k=meta['stage']
    require(type(k) is int and 0<=k<4 and meta['instruction'] in ORDERS)
    require((meta['update'] in UPDATES) if k else meta['update'] is None)
    require(type(meta['opening']) is float and 0<=meta['opening']<=1)
    history=meta['history']
    require(type(history) is list and len(history)==k and all(v in (*OPTIONS[i],'INVALID') for i,v in enumerate(history)))
    return (PROMPT+'\nOriginal instruction: '+meta['instruction']+'\nUser update: '+(meta['update'] or 'none')+
            '\nTools requested: '+(', '.join(history) or 'none')+f"\nCurrent gripper opening: {meta['opening']:.3f}"+
            '\n'+QUESTIONS[k])


def pack(meta,rgb):
    text(meta)
    require(rgb.shape==(2,256,256,3) and rgb.dtype==np.uint8)
    return encode(dict(meta=meta,rgb=base64.b64encode(rgb.tobytes()).decode('ascii')))


def unpack(packet):
    require(0<len(packet)<526000)
    doc=json.loads(packet)
    require(set(doc)=={'meta','rgb'} and encode(doc)==packet)
    desc=text(doc['meta'])
    images=np.frombuffer(base64.b64decode(doc['rgb'],validate=True),np.uint8).reshape(2,256,256,3)
    return doc['meta']['stage'],desc,images


def parse(stage,answer):
    word=answer.strip().upper()
    return word if word in OPTIONS[stage] else 'INVALID'


def check(stage,reply):
    require(set(reply)=={'query','response','choice','tokens','ms'})
    require(all(re.fullmatch('[0-9a-f]{64}',reply[k]) for k in ('query','response')))
    require(reply['choice'] in (*OPTIONS[stage],'INVALID') and type(reply['tokens']) is int
            and 1<=reply['tokens']<=12 and type(reply['ms']) is float and math.isfinite(reply['ms']) and reply['ms']>0)


def synthetic(stage):
    meta=dict(stage=stage,instruction=ORDERS[0],update=UPDATES[1] if stage else None,
              history=['PUDDING','BASKET','RETRY'][:stage],opening=.5)
    return pack(meta,np.full((2,256,256,3),127,np.uint8))


def audit(info,pairs):
    require(info==dict(policy=PIN,prompts=instructions_pin(),torch='2.11.0+cu130',transformers='4.57.6',
                       device='NVIDIA RTX 6000D',dtype='bfloat16',decoder='greedy_sdpa',warmups=2))
    require(len(pairs)==4)
    for stage,pair in enumerate(pairs):
        require(len(pair)==2)
        for r in pair:
            check(stage,r)
            require(r['query']==digest(synthetic(stage)))
        require(all(pair[0][k]==pair[1][k] for k in ('choice','tokens','response')),'non-repeatable output')
    return dict(protocol=VERSION,info=info,pairs=pairs,identical_pairs=4,
                invalid=sum(r['choice']=='INVALID' for pair in pairs for r in pair),real_episodes=0)
