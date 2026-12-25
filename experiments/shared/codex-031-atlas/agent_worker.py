"""AT09t Qwen3-VL-2B: a data-only process; stdout is reserved for bounded JSON messages."""
import argparse
from contextlib import contextmanager,redirect_stdout
import ctypes as ct
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import agent_protocol as wire
from agent_protocol import require


def gpu_idle(memory_used, utilization, compute_apps):
    """Accept N/A utilization only when the memory and process checks are clean."""
    return (utilization in ('0', '[N/A]') and int(memory_used) < 100
            and compute_apps in ('', '[N/A]'))


@contextmanager
def reserve(gpu):
    import fcntl
    require(type(gpu) is int and gpu>=0 and 'torch' not in sys.modules)
    fd=os.open(f'/tmp/vla-diag-{os.getuid()}-gpu{gpu}.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def smi(arg):
            return subprocess.check_output(['nvidia-smi','-i',str(gpu),'--format=csv,noheader,nounits',arg],
                                           text=True,timeout=15).strip()
        uuid,bus,mem,load=smi('--query-gpu=uuid,pci.bus_id,memory.used,utilization.gpu').split(', ')
        require(re.fullmatch(r'GPU-[0-9a-fA-F-]{36}',uuid)
                and gpu_idle(mem, load, smi('--query-compute-apps=pid')),'busy GPU')
        # Some installed drivers reject UUID filters even though index mapping
        # works. The PCI bus check below still proves the logical card identity.
        os.environ.update(CUDA_VISIBLE_DEVICES=str(gpu),CUDA_DEVICE_ORDER='PCI_BUS_ID',HF_HUB_OFFLINE='1',
                          TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',HF_HUB_DISABLE_TELEMETRY='1')
        lib=ct.CDLL('libcuda.so.1'); count=ct.c_int(); found=ct.create_string_buffer(80)
        require(lib.cuInit(0)==0 and lib.cuDeviceGetCount(ct.byref(count))==0 and count.value==1
                and lib.cuDeviceGetPCIBusId(found,len(found),0)==0
                and found.value.decode().lower().lstrip('0')==bus.lower().lstrip('0'),'GPU mismatch')
        yield
    finally:
        os.close(fd)


def build(checkpoint):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vla-diag-multimodel-and-pace'))
    from expansion_contract import verify_snapshot
    require(verify_snapshot(checkpoint,'qwen')==wire.PIN,'weight mismatch')
    import torch,transformers
    from PIL import Image
    from transformers import AutoProcessor,Qwen3VLForConditionalGeneration
    require(torch.cuda.device_count()==1,'unexpected GPU count')
    p=AutoProcessor.from_pretrained(checkpoint,local_files_only=True)
    m=Qwen3VLForConditionalGeneration.from_pretrained(checkpoint,local_files_only=True,use_safetensors=True,
        dtype=torch.bfloat16,attn_implementation='sdpa').to('cuda:0').eval()

    @torch.inference_mode()
    def decide(packet):
        stage,prompt,rgb=wire.unpack(packet)
        torch.cuda.synchronize();start=time.perf_counter_ns()
        content=[{'type':'image'},{'type':'image'},{'type':'text','text':prompt}]
        template=p.apply_chat_template([{'role':'user','content':content}],tokenize=False,add_generation_prompt=True)
        batch=p(text=[template],images=[Image.fromarray(x) for x in rgb],return_tensors='pt').to('cuda:0')
        out=m.generate(**batch,max_new_tokens=12,do_sample=False,num_beams=1)
        suffix=out[0,batch.input_ids.shape[1]:]
        answer=p.decode(suffix,skip_special_tokens=True)
        torch.cuda.synchronize();ms=(time.perf_counter_ns()-start)/1e6
        require(not {'mujoco','libero','robosuite','pose_controls'}.intersection(sys.modules),'scorer visible')
        reply=dict(query=wire.digest(packet),choice=wire.parse(stage,answer),tokens=len(suffix),ms=ms,
                   response=wire.digest(wire.encode([suffix.tolist(),answer])))
        wire.check(stage,reply)
        return reply
    for _ in range(2): decide(wire.synthetic(0))
    info=dict(policy=wire.PIN,prompts=wire.instructions_pin(),torch=torch.__version__,
              transformers=transformers.__version__,dtype='bfloat16',device=torch.cuda.get_device_name(0),
              decoder='greedy_sdpa',warmups=2)
    return decide,info


def run(a,channel):
    def send(msg):
        channel.write(wire.encode(msg)+b'\n');channel.flush()
    if a.verify:
        raw=a.verify.read_bytes().replace(b'\r\n',b'\n')
        doc=json.loads(raw)
        require(wire.encode(wire.audit(doc['info'],doc['pairs']))+b'\n'==raw)
        print(wire.digest(raw),doc['identical_pairs'],doc['invalid'],file=sys.stderr)
        return
    require(a.gpu is not None and a.checkpoint is not None)
    with reserve(a.gpu):
        decide,info=build(a.checkpoint)
        if a.check:
            pairs=[[decide(wire.synthetic(k)) for _ in range(2)] for k in range(4)]
            doc=wire.audit(info,pairs)
            with a.check.open('xb') as f:f.write(wire.encode(doc)+b'\n')
            send(info)
        else:
            send(info)
            for _ in range(256):
                packet=sys.stdin.buffer.readline(526001)
                if not packet or packet==b'QUIT\n':return
                require(packet.endswith(b'\n'))
                send(decide(packet[:-1]))
            raise ValueError('session limit')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--verify',type=Path)
    group.add_argument('--check',type=Path)
    group.add_argument('--serve',action='store_true')
    parser.add_argument('--checkpoint',type=Path)
    parser.add_argument('--gpu',type=int)
    channel=sys.stdout.buffer
    with redirect_stdout(sys.stderr):run(parser.parse_args(),channel)
