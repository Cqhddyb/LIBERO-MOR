"""Exercise the real native wire with a synthetic backend and private host-only role markers."""
from contextlib import nullcontext
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace as NS

import numpy as np

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0] = [str(HERE),str(SCRIPTS)]
import external449 as ext
from external449 import need, core, code

TEXT = 'move the test piece to the tray'
INTERFACE = dict(ext.INTERFACE,name='synthetic-dual-rgb',revision='fixture-no-weights')


class Stub(ext.Policy):
    """Retain the policy's reset, input processing and output conversion, not any learned component."""
    def __init__(self):
        self.ready = False
        self.api = core.helper()
        def seed(n):
            need(n==60500,'seed')
        self.torch = NS(inference_mode=nullcontext,manual_seed=seed)
        self.backend = ext.configure(NS(OpenVLAOFTAdapter=self.fake),'artificial','unused')

    def fake(self,path,**cfg):
        need(cfg.pop('suite') is None and path=='artificial','expected a task-blind fixture')
        cfg = NS(**cfg)
        model = NS(vision_backbone=NS(get_num_images_in_input=lambda:2),norm_stats={core.STATS:{}})
        return NS(cfg=cfg,model=model,processor=1,unnorm_key=cfg.unnorm_key,num_open_loop_steps=8,
                  action_head=1,proprio_projector=1,noisy_action_projector=None,
                  _normalize_gripper_action=self.gripper,_invert_gripper_action=self.invert,
                  _get_action=self.act,_actions=[],reset=self.clear)

    def clear(self):
        self.i = 0
        self.backend._actions.clear()

    def act(self,cfg,model,x,text,**kw):
        i = self.i
        need(i<70 and text==TEXT and set(x)=={'full_image','wrist_image','state'}, 'leak or stale queue')
        need(x['full_image'][252,251].tolist()==[2,i,17] and x['wrist_image'][245,247].tolist()==[99,13,i],
             'wrong image, order, or rotation')
        need(x['state'].tolist()==[i/128.,0.,.25,0.,0.,0.,.125,-.125], 'wrong state')
        self.i += 1
        out = np.zeros((8,7),dtype=np.float32)
        out[:,0] = i/128.
        out[:,1] = np.arange(8)/8.
        out[:,3] = -1.125
        out[:,6] = [.25,.75]*4
        return out

    @staticmethod
    def gripper(y,binarize):
        need(binarize,'wrong codec')
        y[-1] = np.sign(2*y[-1]-1)
        return y

    @staticmethod
    def invert(y):
        y[-1] *= -1
        return y


def inputs(i):
    a = np.zeros((256,256,3),np.uint8)
    b = a.copy()
    a[3,4] = [2,i,17]
    b[10,8] = [99,13,i]
    return dict(instruction=TEXT,agentview_image=a,robot0_eye_in_hand_image=b,
                robot0_eef_pos=np.array([i/128.,0.,.25],np.float32),
                robot0_eef_quat=np.array([0.,0.,0.,1.],np.float32),
                robot0_gripper_qpos=np.array([.125,-.125],np.float32))


def series(client,role):
    client.reset()
    need(not client.queue,'leftover action')
    packets,tape = [],[]
    send = client.exchange
    def log(data):
        header,payload = data.split(b'\n',1)
        original = inputs(len(packets))
        images = ['agentview_image','robot0_eye_in_hand_image']
        state = {k:v.tolist() for k,v in original.items() if k.startswith('robot0_') and k not in images}
        need(json.loads(header)==dict(op='predict',state=dict(state,instruction=TEXT),views=images) and
             payload==b''.join(original[k].tobytes() for k in images), 'unexpected wire bytes')
        packets.append(sha256(data).hexdigest())
        return send(data)
    client.exchange = log
    try:
        for i in range(70):
            obs = dict(inputs(i),role=role,task_id=role,grant=role+str(i),privileged='never send')
            for t in range(8):
                r = client.infer_step(obs)
                need(r['replan_called']==(t==0),'wrong cadence')
                expected = np.array([i/128.,t/8.,0.,-1.,0.,0.,1. if not t%2 else -1.],np.float32)
                need(r['action'].tobytes()==expected.tobytes(),'delivery mismatch')
                tape.append(r['action'])
    finally:
        client.exchange = send
    need(len(set(packets))==70 and len(tape)==560 and not client.queue, 'incomplete transport')
    return dict(packets=code.pin(packets),tape=sha256(np.stack(tape).tobytes()).hexdigest())


def run():
    from vla_diag import Client,contract
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp)/'fixture.py'
        file.write_text(f'import sys\nsys.path.insert(0,{str(HERE)!r})\nfrom transport449 import INTERFACE, Stub as Policy\n',
                        encoding='utf8')
        env = dict(os.environ, CUDA_VISIBLE_DEVICES='-1', HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
                   OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
        with subprocess.Popen([sys.executable,'-B','-I',str(SCRIPTS/'vla_diag_worker.py'),str(file)],cwd=tmp,
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env) as proc:
            try:
                client = Client(proc,file)
                need(client.spec==contract(INTERFACE),'interface drift')
                direct = series(client,'direct')
                client.queue.append(np.ones(7,dtype=np.float32))
                other = series(client,'delegated')
                proc.stdin.close()
                need(proc.wait(timeout=30)==0 and not proc.stdout.read(1) and direct==other,'role or exit mismatch')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    return dict(synthetic=True,blocks_each=70,commands_each=560,matched=direct,roles=['direct','delegated'],
                actual_model_calls=0,simulated_ticks=0,score=None)


if __name__=='__main__':
    doc = run()
    print(json.dumps(doc,sort_keys=True))
    if sys.argv[1:]==['--write']:
        with (HERE/'transport.json').open('xb') as f:
            f.write(json.dumps(doc,sort_keys=True,indent=2).encode()+b'\n')
    need(sys.argv[1:] in ([],['--write']) and code.pin(doc)==code.pin(json.loads((HERE/'transport.json').read_bytes())),
         'original fixture changed')
