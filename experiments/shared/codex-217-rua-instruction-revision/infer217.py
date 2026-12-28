"""Text-only, stateless Qwen supervisor. The worker receives no roster, labels or simulator."""
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-205-rua-sensor-arrival'))
import infer205 as backend
from infer205 import MODELS, encode, need, sha


def profile(model):
    p = backend.profile(model)
    p['sources'][Path(__file__).name] = sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n'))
    return dict(p,task='slide-instruction-v1',menu=['A','B'],modality='text',adapter='one_message')


def serve(model,root,out,channel):
    out.mkdir()
    generate = backend.ready(model,root.resolve(strict=True))
    checks = [generate(backend.CALIBRATION) for _ in range(4)]
    a,b = [{k:v for k,v in c.items() if k!='local_ns'} for c in checks[2:]]
    need(a==b,'unstable calibration')
    with (out/'gate.json').open('xb') as f:
        f.write(encode(dict(profile=profile(model),checks=checks))+b'\n')
    seen = set()
    with (out/'calls.jsonl').open('xb') as stream:
        while line := sys.stdin.buffer.readline(4097):
            need(len(line)<=4096 and line.endswith(b'\n'),'bad payload size')
            doc = json.loads(line)
            need(set(doc)=={'text'} and type(doc['text']) is str and line==encode(doc)+b'\n','unexpected input')
            key = sha(doc['text'].encode())
            need(key not in seen,'duplicate input')
            seen.add(key)
            with (out/(key+'.sent')).open('xb') as f:
                f.write(encode(key)+b'\n')
            receipt = generate(doc['text'])
            need(receipt['prompt']==key,'different input')
            stream.write(encode(receipt)+b'\n')
            stream.flush()
            letter = receipt['decoded'].strip().upper()
            channel.write(encode(dict(question=key,answer=letter if letter in ('A','B') else 'INVALID'))+b'\n')
            channel.flush()


if __name__=='__main__':
    channel = sys.stdout.buffer
    with redirect_stdout(sys.stderr):
        serve(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]),channel)
