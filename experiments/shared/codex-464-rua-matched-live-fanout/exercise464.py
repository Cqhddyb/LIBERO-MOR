"""Disconnected conformance example: real typed wire adapters, synthetic image/command sinks.

No real model, policy file, environment or private journal. All mock costs are artificial.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-459-atlas-oft-native-pairs')]
import bridge464
from test_matched464 import Fixture, TEXT
import transport459 as original
import test459
from vla_diag_rua_matched import pin, H, ARMS, audit, register, require


def exercise():
    demo = Fixture()
    actor = original.panel.verified(original.panel.HERE/'plan.json',original.PLAN)['actor']
    counted = dict(brain=0,motor=0,done=0)

    def block():
        x = np.zeros((H,7),np.float32)
        x[:,6] = np.arange(H)/8-.375
        x[0,1] = -0.
        return x

    def upper(data,cut):
        mode,i,digest = json.loads(data[16:])
        counted[mode] += 1
        marker = mode=='done'
        direct = block()
        direct[3:,0] = .25
        header = sha256(data).digest()+bytes([marker,marker or i%2==0])+bytes(8)
        return header if marker else header+direct.astype('<f4').tobytes()

    def motor(data,cut):
        head,pixels = data.split(b'\n',1)
        obj = json.loads(head)
        require(obj['state']['instruction']==TEXT and len(pixels)==2*original.IMAGE and
                pixels[:3]==bytes([4,5,0]) and pixels[original.IMAGE:original.IMAGE+3]==bytes([4,5,1]),
                'the synthetic native motor did not receive the original bottom rows')
        counted['motor'] += 1
        return test459.binary(dict(chunk=block().tolist(),ms=.000001))

    demo.workers = dict(brain=bridge464.brain_worker(pin('brain'),upper,prepare_model=demo.prepare),
                        motor=bridge464.native_oft(actor,test459.handshake(actor),motor))
    demo.reg = register(pin('artificial'),pin('fake sensor'),TEXT,pin('brain'),pin(actor),reports=True)
    trace = demo.run()
    report = audit(demo.reg,trace)
    require(counted=={k:v['calls'] for k,v in report['costs'].items()}==dict(brain=102,motor=102,done=3),
            'unmatched call ledger')
    return dict(synthetic=True, models=0, physics=0, score=None, pace=None,
                calls=counted, deliveries={k:v['deliveries'] for k,v in report['costs'].items()},
                first_writer_tick=report['first_writer_tick'],first_action_tick=report['first_action_tick'],
                permissions={a:{k:report['arms'][a][k] for k in
                             ('returns','redelegations','terminal_returns','to_brain','offered','requested',
                              'reclaimed','changed')} for a in ARMS})


if __name__=='__main__':
    print(json.dumps(exercise(),sort_keys=True,indent=2))
