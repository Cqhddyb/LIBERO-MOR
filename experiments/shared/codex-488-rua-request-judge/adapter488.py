"""Standalone example: replace adjudicate() with a trusted local evaluator, never a policy."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def adjudicate(q):
    # The physical criterion is independent of the writer and agent report.
    return ('1' not in q['finger_contact'][-10:] and
            all(q['atoms'][atom][-10:]=='1'*10 for atom in q['required']))


def encode(obj):
    return json.dumps(obj, separators=(',',':'), sort_keys=True, ensure_ascii=True, allow_nan=False).encode('ascii')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kit',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--pin',required=True)
    a = p.parse_args()
    raw = a.kit.read_bytes()
    doc = json.loads(raw)
    if raw != encode(doc)+b'\n' or sha256(encode(doc)).hexdigest()!=a.pin or doc['schema']!='rua-request-judge-v1':
        raise SystemExit('wrong fixture kit or pin')
    actor = sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    answers = [dict(id=q['id'],strict=adjudicate(q)) for q in doc['questions']]
    if len(answers)!=640 or any(type(x['strict']) is not bool for x in answers):
        raise SystemExit('expected one boolean per question')
    body = encode(dict(schema=doc['schema']+'-answers',kit_sha256=a.pin,judge_sha256=actor,answers=answers))
    with a.out.open('xb') as f:
        f.write(body+b'\n')
    print('--actor',actor,'--seal',sha256(body).hexdigest())


if __name__=='__main__':
    main()
