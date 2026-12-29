"""Pinned 2B text worker. Same request parser, next-token readout and envelope as 251."""
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
if not (HERE/'infer251.py').exists():
    sys.path[:0] = [str(HERE.parent/'codex-251-rua-anonymous-skill-choice'),str(HERE.parent/'vla-diag-multimodel-and-pace')]
import infer251 as prior
from infer251 import encode, require, result, sha, unpack, SYNTHETIC

STACK = dict(prior.STACK,torch='2.11.0+cu130')
PINS = HERE if (HERE/'expansion_pins.json').exists() else HERE.parent/'vla-diag-multimodel-and-pace'


def profile():
    files = [HERE/'infer253.py',Path(prior.__file__),Path(prior.route_worker.__file__),
             PINS/'expansion_contract.py',PINS/'expansion_pins.json']
    sums = {f.name:sha(f.read_bytes().replace(b'\r\n',b'\n')) for f in files}
    require(sums['expansion_pins.json']=='91a86249fbca6efa4e7ae07bd0d29b1a7d9809926cc974224ad0212c61234a99' and
            sums['expansion_contract.py']=='f8593cb2fa2a6d5b379759a3b808176e5a6d9542f1fbea19e536bd9e8543a64a')
    revision = json.loads(files[-1].read_bytes())['qwen']['revision']
    return dict(schema='anonymous-2b-local-v1',model=revision,stack=STACK,device='cpu',threads=8,
                dtype='bfloat16',attention='sdpa',generation='next-token-A-B-tie-A',sources=sums)


def serve(checkpoint, output):
    from importlib.metadata import version
    require(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('HF_HUB_OFFLINE')=='1' and
            os.environ.get('TRANSFORMERS_OFFLINE')=='1' and all(version(k)==v for k,v in STACK.items()))
    settings = profile()
    import expansion_contract as contract
    require(checkpoint.resolve(strict=True)==checkpoint and
            all((checkpoint/f).resolve(strict=True)==checkpoint/f for f in contract.PINS['qwen']['files']) and
            contract.verify_snapshot(checkpoint,'qwen')==settings['model'])
    import torch
    from transformers import AutoProcessor,Qwen3VLForConditionalGeneration
    require(torch.cuda.device_count()==0 and torch.get_num_threads()==8)
    torch.set_num_interop_threads(1)
    proc = AutoProcessor.from_pretrained(checkpoint,local_files_only=True)
    ids = [proc.tokenizer.encode(t,add_special_tokens=False) for t in ('A','B')]
    require(ids==[[32],[33]])
    net = Qwen3VLForConditionalGeneration.from_pretrained(checkpoint,local_files_only=True,use_safetensors=True,
                                dtype=torch.bfloat16,attn_implementation='sdpa').eval()
    require(net.device.type=='cpu' and net.dtype==torch.bfloat16)

    @torch.inference_mode()
    def predict(raw):
        t0 = time.perf_counter_ns()
        text = unpack(raw)
        messages = [{'role':'user','content':[{'type':'text','text':text}]}]
        rendered = proc.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
        batch = proc(text=[rendered],return_tensors='pt')
        seq = batch.input_ids
        require(seq.shape[0]==1 and 0<seq.shape[1]<=512 and int(batch.attention_mask.sum())==seq.shape[1])
        pred = net(input_ids=seq, attention_mask=batch.attention_mask, use_cache=False, logits_to_keep=1,
                   return_dict=True).logits
        require(tuple(pred.shape[:2])==(1,1))
        choice = result(*pred[0,0,[32,33]].float().tolist())
        record = dict(question=sha(raw), input_tokens=seq.shape[1],token_digest=sha(encode(seq[0].tolist())),**choice)
        require(not {'mujoco','libero','robosuite','vla_diag_rua_transfer','exam251','host253'}.intersection(sys.modules))
        return dict(record,local_ns=time.perf_counter_ns()-t0)

    def emit(value):
        output.write(encode(value)+b'\n')
        output.flush()

    probe = encode(dict(text=SYNTHETIC))
    for _ in range(2):
        predict(probe)
    checks = [predict(probe) for _ in range(2)]
    require(dict(checks[0],local_ns=0)==dict(checks[1],local_ns=0))
    emit(dict(profile=settings,ids=[32,33],checks=checks))
    seen = set()
    while line := sys.stdin.buffer.readline(1602):
        require(line.endswith(b'\n') and line[:-1]!=probe and sha(line[:-1]) not in seen)
        seen.add(sha(line[:-1]))
        emit(predict(line[:-1]))


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]),channel)
