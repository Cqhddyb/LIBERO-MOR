"""AT09j data-only worker. Receives only the current question and a pair of RGB frames."""
import argparse
import base64
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
import time

import numpy as np
import agent_protocol as wire
from agent_protocol import encode, digest, require
from agent_worker import reserve

INFO = dict(policy=wire.PIN,torch='2.11.0+cu130',transformers='4.57.6',dtype='bfloat16',
            device='NVIDIA RTX 6000D',decoder='greedy_sdpa',warmups=2)
STAGES = (1,3)


def identity(stage,text,pins):
    require(stage in STAGES and type(text) is str and text.isascii() and 0<len(text)<=2000)
    require(len(pins)==2 and all(len(p)==64 for p in pins))
    return digest(encode([stage,text,pins]))


def rgb_pins(rgb):
    require(rgb.dtype==np.uint8 and rgb.shape==(2,256,256,3))
    return [digest(x.tobytes()) for x in rgb]


def pack(stage,text,rgb):
    identity(stage,text,rgb_pins(rgb))
    return encode([stage,text,base64.b64encode(rgb.tobytes()).decode('ascii')])


def unpack(packet):
    stage,text,img=json.loads(packet)
    rgb=np.frombuffer(base64.b64decode(img,validate=True),np.uint8).reshape(2,256,256,3)
    require(pack(stage,text,rgb)==packet)
    return stage,text,rgb


def synthetic(k):
    require(k in STAGES)
    return k,('Reply PLATE or BASKET.' if k==1 else 'Reply DONE or FAILED.'),np.full((2,256,256,3),127,np.uint8)


def audit(info,checks):
    require(info==INFO and len(checks)==2,'model profile')
    for k,pair in zip(STAGES,checks,strict=True):
        _,text,img=synthetic(k)
        require(len(pair)==2)
        for r in pair:
            wire.check(k,r)
            require(r['query']==identity(k,text,rgb_pins(img)))
        require(all(pair[0][n]==pair[1][n] for n in ('choice','response','tokens')),'non-repeatable worker')


def run(args,output):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vla-diag-multimodel-and-pace'))
    from expansion_contract import verify_snapshot
    require(verify_snapshot(args.checkpoint,'qwen')==wire.PIN)
    import torch,transformers
    from PIL import Image
    from transformers import AutoProcessor,Qwen3VLForConditionalGeneration
    require(torch.cuda.device_count()==1)
    info=dict(INFO,torch=torch.__version__,transformers=transformers.__version__,device=torch.cuda.get_device_name(0))
    require(info==INFO)
    p=AutoProcessor.from_pretrained(args.checkpoint,local_files_only=True)
    model=Qwen3VLForConditionalGeneration.from_pretrained(args.checkpoint,local_files_only=True,
          use_safetensors=True,dtype=torch.bfloat16,attn_implementation='sdpa').to('cuda:0').eval()

    @torch.inference_mode()
    def infer(k,text,images):
        key=identity(k,text,rgb_pins(images))
        torch.cuda.synchronize()
        start=time.perf_counter_ns()
        content=[{'type':'image'},{'type':'image'},{'type':'text','text':text}]
        rendered=p.apply_chat_template([{'role':'user','content':content}],tokenize=False,add_generation_prompt=True)
        batch=p(text=[rendered],images=[Image.fromarray(x) for x in images],return_tensors='pt').to('cuda:0')
        out=model.generate(**batch,max_new_tokens=12,do_sample=False,num_beams=1)
        tokens=out[0,batch.input_ids.shape[1]:]
        answer=p.decode(tokens,skip_special_tokens=True)
        torch.cuda.synchronize()
        ms=(time.perf_counter_ns()-start)/1e6
        require(not {'mujoco','libero','robosuite','experience_bank','experience_exam','pose_controls'}&sys.modules.keys())
        r=dict(query=key,choice=wire.parse(k,answer),tokens=len(tokens),ms=ms,
               response=digest(encode([tokens.tolist(),answer])))
        wire.check(k,r)
        return r

    def send(doc):
        output.write(encode(doc)+b'\n')
        output.flush()

    for k in STAGES: infer(*synthetic(k))
    checks=[[infer(*synthetic(k)) for _ in range(2)] for k in STAGES]
    audit(info,checks)
    send(dict(info=info,checks=checks))
    for _ in range(97):
        raw=sys.stdin.buffer.readline(530001)
        if raw==b'QUIT\n':return
        require(0<len(raw)<=530000 and raw.endswith(b'\n'))
        send(infer(*unpack(raw[:-1])))
    raise ValueError('session cap')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--gpu',type=int,required=True)
    ap.add_argument('--checkpoint',type=Path,required=True)
    args=ap.parse_args()
    output=sys.stdout.buffer
    with redirect_stdout(sys.stderr),reserve(args.gpu):run(args,output)
