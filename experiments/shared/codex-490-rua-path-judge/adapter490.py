"""Portable, evaluator-only stream adapter. Does not call a policy or access future frames."""
import argparse
from collections import deque
from hashlib import sha256
import json
from pathlib import Path


class Judge:
    """Replace this class with your own judge. Start a new instance for every execution."""
    def __init__(self, instruction, required, default_required, has_bystander):
        self.required = required
        self.window = deque(maxlen=10)
        self.has_bystander = has_bystander

    def observe(self, atoms, receiver_contact, nonreceiver_contact, bystander_tilt, bystander_finger):
        met = all(atoms[k] for k in self.required)
        relaxed = met and not nonreceiver_contact
        self.window.append((relaxed and not receiver_contact, relaxed, bystander_tilt))
        if len(self.window)<10:
            return None
        strict, weak, side = zip(*self.window)
        return all(strict), all(weak), all(side) if self.has_bystander else None


def answer(q):
    has = q['bystander_tilt'] is not None
    judge = Judge(q['instruction'],q['required'],q['default_required'],has)
    columns = [[],[],[]]
    for i in range(520):
        def bit(s):
            return s[i]=='1' if s is not None else None
        result = judge.observe({k:bit(v) for k,v in q['atoms'].items()}, bit(q['receiver_contact']),
                               bit(q['nonreceiver_contact']),bit(q['bystander_tilt']),bit(q['bystander_finger']))
        if i<9:
            if result is not None:
                raise ValueError('too early for a ten-step judgment')
            continue
        for k,(col,v) in enumerate(zip(columns,result,strict=True)):
            if k==2 and not has:
                if v is not None:
                    raise ValueError('no scored bystander here')
            elif type(v) is not bool:
                raise ValueError('expected a Boolean')
            else:
                col.append('1' if v else '0')
    return dict(id=q['id'],strict=''.join(columns[0]),relaxed=''.join(columns[1]),
                bystander=''.join(columns[2]) if has else None)


def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('kit',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--pin',required=True)
    args = cli.parse_args()
    raw = args.kit.read_bytes()
    kit = json.loads(raw)
    if (encode(kit)+b'\n'!=raw or sha256(encode(kit)).hexdigest()!=args.pin or
        kit['schema']!='rua-path-judge-v1' or len(kit['paths'])!=14):
        raise SystemExit('wrong motion kit')
    actor = sha256(Path(__file__).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    data = encode(dict(schema=kit['schema']+'-answers',kit_sha256=args.pin,judge_sha256=actor,
                       answers=[answer(q) for q in kit['paths']]))
    with args.out.open('xb') as f:
        f.write(data+b'\n')
    print('--actor',actor,'--seal',sha256(data).hexdigest())
