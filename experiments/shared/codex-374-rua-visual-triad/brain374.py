"""Standalone 8B visual worker. Enrollment and forward pass as in 369; new calibrated transport."""
from contextlib import redirect_stdout
from importlib.metadata import version
import os
from pathlib import Path
import sys
from time import perf_counter_ns as now

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import policy374 as transport
from policy374 import prev as p, enc, need, sha
from brain369 import MODEL, STACK, IDS, verify


def serve(root,anchor,channel):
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
    need([proc.tokenizer.encode(s,add_special_tokens=False) for s in 'ABCD']==[[k] for k in IDS],'token drift')
    net = Qwen3VLForConditionalGeneration.from_pretrained(root,**args,use_safetensors=True,dtype=torch.bfloat16,
                                                         attn_implementation='sdpa').eval()
    need(net.dtype==torch.bfloat16 and all(v.device.type=='cpu' for v in net.parameters()),'device drift')

    def emit(row):
        channel.write(enc(row)+b'\n')
        channel.flush()

    @torch.inference_mode()
    def predict(text,rgb):
        dialog = [{'role':'user','content':[{'type':'image'},{'type':'text','text':text}]}]
        prompt = proc.apply_chat_template(dialog,tokenize=False,add_generation_prompt=True)
        images = [Image.frombytes('RGB',(256,256),rgb)]
        inputs = proc(text=[prompt],images=images,return_tensors='pt')
        tokens = inputs.input_ids.tolist()[0]
        scores = net(**inputs,use_cache=False,logits_to_keep=1).logits[0,-1,IDS].float().tolist()
        need(not torch.cuda.is_initialized() and not {'libero','robosuite','mujoco'}&set(sys.modules),'isolation drift')
        return dict(prompt=sha(text.encode()),tokens=sha(enc(tokens)),length=len(tokens),logits=scores)

    checks = []
    for s in 'ADAD':
        row = predict('For this communication check, reply with the single letter '+s+'.',bytes(p.SIZE))
        need('ABCD'[p.choice(row['logits'])[0]]==s,'incorrect synthetic response')
        checks.append(row)
    need(checks[:2]==checks[2:],'unstable synthetic response')
    profile = dict(checks=checks,stack=STACK,snapshot=MODEL,cue=sha(p.CUE.encode()),tokens=IDS,
                   code=[sha((HERE/n).read_bytes()) for n in ('brain374.py','policy374.py','brain369.py','policy369.py')])
    if anchor=='check':
        emit(profile)
        return
    need(sha(enc(profile))==anchor,'enrollment mismatch')
    bank = sys.stdin.buffer.read(transport.SIZE)
    need(len(bank)==transport.SIZE,'missing calibrated actions')
    emit(dict(motor=sha(bank),anchor=anchor))
    while inputs := transport.receive(sys.stdin.buffer):
        data,x,_,text,rgb = inputs
        start = now()
        result = predict(p.CUE.format(text),rgb)
        emit(transport.reply(data,x,bank,start,**result))


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),sys.argv[2],channel)
