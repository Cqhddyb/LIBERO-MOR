"""Terminal-only variant of 138. Same isolated 8B worker; no skill or simulator access."""
from __future__ import annotations

from contextlib import redirect_stdout
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
for name in ('codex-137-rua-tree-real-worker','codex-030-benchmark-execution'):
    sys.path.insert(0,str(HERE.parent/name))
import infer137 as small
from infer137 import LIMITS, WORDS, encode, need, sha, synthetic, unpack
import route_worker as route


def profile():
    doc = small.profile()
    for p in (Path(__file__),Path(route.__file__),Path(route.__file__).with_name('router8_pin.json')):
        doc['sources'][p.name] = sha(p.read_bytes().replace(b'\r\n',b'\n'))
    return {**doc,'model':route.pin()['revision'],'torch':'2.11.0+cu128'}


def serve(checkpoint,out,channel):
    out.mkdir()
    settings = profile()
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1'
         and route.verify_8b(checkpoint)==settings['model'],'wrong environment or snapshot')
    from PIL import Image
    import torch
    import transformers
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    need(torch.cuda.device_count()==0 and torch.get_num_threads()==8 and
         torch.__version__==settings['torch'] and transformers.__version__==settings['transformers'],'wrong stack')
    processor = AutoProcessor.from_pretrained(checkpoint,local_files_only=True)
    model = Qwen3VLForConditionalGeneration.from_pretrained(checkpoint,local_files_only=True,
        use_safetensors=True,dtype=torch.bfloat16,attn_implementation='sdpa').eval()
    need(model.device.type=='cpu' and model.dtype==torch.bfloat16,'wrong placement')

    @torch.inference_mode()
    def decide(packet):
        stage,key,text,views = unpack(packet)
        start = time.perf_counter_ns()
        content = [{'type':'image'},{'type':'image'},{'type':'text','text':text}]
        template = processor.apply_chat_template([{'role':'user','content':content}],
                                                  tokenize=False,add_generation_prompt=True)
        batch = processor(text=[template],images=[Image.fromarray(v) for v in views],return_tensors='pt')
        output = model.generate(**batch,max_new_tokens=LIMITS[stage],do_sample=False,num_beams=1)
        n = batch.input_ids.shape[1]
        suffix = output[0,n:]
        raw = processor.decode(suffix,skip_special_tokens=True)
        ns = time.perf_counter_ns()-start
        word = raw.strip().upper()
        need(not {'mujoco','libero','robosuite','vla_diag_rua_tree','freeze153','exam153'}.intersection(sys.modules),'not isolated')
        return dict(stage=stage,question=key,answer=word if word in WORDS[stage] else 'INVALID',
                    prompt=sha(text.encode()),packet=sha(packet),input_tokens=n,tokens=len(suffix),local_ns=ns,
                    response=sha(encode([suffix.tolist(),raw])))

    for _ in range(2):
        decide(synthetic())
    checks = [decide(synthetic()) for _ in range(2)]
    need(all(checks[0][k]==checks[1][k] for k in checks[0] if k!='local_ns'),'unstable gate')
    with (out/'gate.json').open('xb') as f:
        f.write(encode(dict(profile=settings,checks=checks))+b'\n')
    seen = set()
    with (out/'calls.jsonl').open('xb') as f:
        while line := sys.stdin.buffer.readline(530001):
            need(line.endswith(b'\n') and len(line)<=530000,'oversized message')
            packet = line[:-1]
            stage,key,_,_ = unpack(packet)
            need(stage==3 and key not in seen,'duplicate or unexpected model input')
            seen.add(key)
            r = decide(packet)
            f.write(encode(r)+b'\n')
            f.flush()
            channel.write(encode(dict(question=key,answer=r['answer']))+b'\n')
            channel.flush()


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),Path(sys.argv[2]),channel)
