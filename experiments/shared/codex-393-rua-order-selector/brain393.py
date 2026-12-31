"""Constrained CPU tool selection. Only a framed prompt and raw RGBs cross the input pipe."""
from contextlib import redirect_stdout
from importlib.metadata import version
import os
from pathlib import Path
import sys
from time import perf_counter_ns as now

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from wire379 import CAP, enc, need, receive, sha
from grammar393 import bind, checks as fixtures, decision
from brain369 import MODEL, STACK, verify


def serve(root,anchor,out):
    need(sys.flags.isolated and sys.flags.no_site and sys.version.split()[0]=='3.12.16' and
         {k:version(k) for k in STACK}==STACK and os.getenv('CUDA_VISIBLE_DEVICES')=='' and
         all(os.getenv(k)=='1' for k in ('HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE')),'profile drift')
    verify(root)
    import torch
    from PIL import Image
    from transformers import AutoProcessor,Qwen3VLForConditionalGeneration
    need(torch.__version__=='2.7.1+cu126' and torch.cuda.device_count()==0,'unexpected device')
    torch.set_num_threads(8)
    torch.set_num_interop_threads(1)
    torch.manual_seed(0)
    args = dict(local_files_only=True,trust_remote_code=False)
    proc = AutoProcessor.from_pretrained(root,**args)
    net = Qwen3VLForConditionalGeneration.from_pretrained(root,**args,use_safetensors=True,dtype=torch.bfloat16,
                                                         attn_implementation='sdpa').eval()
    need(net.dtype==torch.bfloat16 and all(v.device.type=='cpu' for v in net.parameters()),'device drift')

    def emit(row):
        out.write(enc(row)+b'\n')
        out.flush()

    @torch.inference_mode()
    def generate(prompt,frames):
        images = [Image.frombytes('RGB',(256,256),raw) for raw in frames]
        content = [{'type':'image'} for _ in images]+[{'type':'text','text':prompt}]
        text = proc.apply_chat_template([{'role':'user','content':content}],tokenize=False,add_generation_prompt=True)
        x = proc(text=[text],images=images,return_tensors='pt')
        tokens = x.input_ids.tolist()[0]
        need(len(x.image_grid_thw)==len(frames),'vision grid drift')
        stop = net.generation_config.eos_token_id
        eos = stop[0] if isinstance(stop,list) else stop
        allowed = bind(proc.tokenizer,eos,len(frames),len(tokens))
        output = net.generate(**x,do_sample=False,num_beams=1,max_new_tokens=CAP,use_cache=True,
                              prefix_allowed_tokens_fn=allowed)
        ids = output[0,len(tokens):].tolist()
        decoded = proc.tokenizer.decode(ids,skip_special_tokens=True,clean_up_tokenization_spaces=False)
        need(not torch.cuda.is_initialized() and not {'libero','mujoco','robosuite'}&set(sys.modules) and
             0<len(ids)<=CAP,'isolation or generation bound')
        return dict(input_tokens=sha(enc(tokens)),length=len(tokens),generated=ids,text=decoded,
                    prompt=sha(prompt.encode()),images=[sha(b) for b in frames])

    checks = []
    for prompt,frames,_,_ in fixtures()*2:
        checks.append(generate(prompt,frames))
    profile = dict(protocol='ordered-tools-v1',checks=checks,stack=STACK,snapshot=MODEL,cap=CAP,
                   code=[sha((HERE/n).read_bytes()) for n in ('brain393.py','grammar393.py','grammar385.py','wire379.py',
                                                              'brain369.py','policy369.py')])
    if anchor=='check':
        emit(profile)
        return
    need(sha(enc(profile))==anchor and checks[:4]==checks[4:] and
         all(decision(r['text'],k)==v for r,(_,_,k,v) in zip(checks,fixtures()*2,strict=True)),'endpoint drift')
    emit(dict(anchor=anchor))
    while data := receive(sys.stdin.buffer):
        raw,prompt,frames = data
        start = now()
        row = generate(prompt,frames)
        emit(dict(row,packet=sha(raw),ns=now()-start))


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),sys.argv[2],channel)
