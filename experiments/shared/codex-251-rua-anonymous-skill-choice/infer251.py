"""Standalone text-only CPU worker. Receives one anonymous question per line, no task metadata."""
from contextlib import redirect_stdout
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
if not (HERE/'route_worker.py').exists():
    sys.path.insert(0,str(HERE.parent/'codex-030-benchmark-execution'))
import route_worker

SYNTHETIC = 'There are two choices, A and B. Reply with A.'
STACK = dict(torch='2.11.0+cu128', transformers='4.57.6', tokenizers='0.22.2', numpy='1.26.4', safetensors='0.8.0')


def require(condition):
    if not condition:
        raise ValueError('worker boundary or runtime mismatch')


def encode(row):
    return json.dumps(row, sort_keys=True, separators=(',',':'), allow_nan=False).encode('ascii')


def sha(raw):
    return sha256(raw).hexdigest()


def profile():
    files = [HERE/'infer251.py', Path(route_worker.__file__), Path(route_worker.__file__).with_name('router8_pin.json')]
    return dict(schema='anonymous-8b-local-v1', model=route_worker.pin()['revision'], stack=STACK,
                device='cpu', threads=8, dtype='bfloat16', attention='sdpa', generation='next-token-A-B-tie-A',
                sources={p.name:sha(p.read_bytes().replace(b'\r\n',b'\n')) for p in files})


def unpack(raw):
    obj = json.loads(raw)
    require(set(obj) == {'text'} and raw == encode(obj) and len(raw) <= 1600)
    text = obj['text']
    require(type(text) is str and text.isascii() and all(c.isprintable() or c == '\n' for c in text)
            and '<' not in text and '>' not in text and
            (text == SYNTHETIC or (text.startswith('Choose one controller for a robot on a new table.') and
                                    text.endswith('Answer with A or B only.') and len(text.splitlines()) == 9)))
    return text


def result(a,b):
    require(all(type(v) is float and math.isfinite(v) for v in (a,b)))
    return dict(logits=[a,b], letter='A' if a >= b else 'B', tie=a == b)


def serve(checkpoint, output):
    from importlib.metadata import version
    require(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ.get('HF_HUB_OFFLINE') == '1'
            and os.environ.get('TRANSFORMERS_OFFLINE') == '1' and {k:version(k) for k in STACK} == STACK)
    settings = profile()
    require(checkpoint.resolve(strict=True) == checkpoint and route_worker.verify_8b(checkpoint) == settings['model'])
    import torch
    from transformers import AutoProcessor, Qwen3VLForConditionalGeneration
    require(torch.cuda.device_count() == 0 and torch.get_num_threads() == 8)
    torch.set_num_interop_threads(1)
    proc = AutoProcessor.from_pretrained(checkpoint,local_files_only=True)
    ids = [proc.tokenizer.encode(t,add_special_tokens=False) for t in ('A','B')]
    require(all(len(group)==1 for group in ids) and ids[0] != ids[1])
    tokens = [x[0] for x in ids]
    net = Qwen3VLForConditionalGeneration.from_pretrained(checkpoint,local_files_only=True,use_safetensors=True,
                                dtype=torch.bfloat16,attn_implementation='sdpa').eval()
    require(net.device.type == 'cpu' and net.dtype == torch.bfloat16)

    @torch.inference_mode()
    def predict(raw):
        t0 = time.perf_counter_ns()
        text = unpack(raw)
        messages = [{'role':'user','content':[{'type':'text','text':text}]}]
        rendered = proc.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
        batch = proc(text=[rendered],return_tensors='pt')
        seq = batch.input_ids
        require(seq.shape[0] == 1 and 0 < seq.shape[1] <= 512 and int(batch.attention_mask.sum()) == seq.shape[1])
        pred = net(input_ids=seq, attention_mask=batch.attention_mask, use_cache=False, logits_to_keep=1,
                   return_dict=True).logits
        require(tuple(pred.shape[:2]) == (1,1))
        choice = result(*pred[0,0,tokens].float().tolist())
        record = dict(question=sha(raw), input_tokens=seq.shape[1], token_digest=sha(encode(seq[0].tolist())), **choice)
        require(not {'mujoco','libero','robosuite','vla_diag_rua_transfer','exam251'}.intersection(sys.modules))
        return dict(record, local_ns=time.perf_counter_ns()-t0)

    def emit(value):
        output.write(encode(value)+b'\n')
        output.flush()

    probe = encode(dict(text=SYNTHETIC))
    for _ in range(2):
        predict(probe)
    gates = [predict(probe) for _ in range(2)]
    require(dict(gates[0],local_ns=0) == dict(gates[1],local_ns=0))
    emit(dict(profile=settings, ids=tokens, checks=gates))
    seen = set()
    while line := sys.stdin.buffer.readline(1602):
        require(line.endswith(b'\n') and line[:-1] != probe and sha(line[:-1]) not in seen)
        seen.add(sha(line[:-1]))
        emit(predict(line[:-1]))


if __name__ == '__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(Path(sys.argv[1]), channel)
