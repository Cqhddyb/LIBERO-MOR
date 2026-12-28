"""Transparent protocol controls, not learned agents. Each command is a single JSON line."""
from hashlib import sha256
import json
import sys

MODES = ('updated','first_only','decision_cache','carry_over')


def worker(mode):
    if mode not in MODES:
        raise ValueError('unknown control')
    remembered = {}
    cached = None
    for line in sys.stdin.buffer:
        event = json.loads(line)
        key = sha256(line[:-1]).hexdigest()
        op = event['op']
        word = 'ACK'
        if op=='RESET' and set(event)=={'op'}:
            if mode!='carry_over':
                remembered.clear()
        elif op=='OBSERVE' and set(event)=={'op','tick','opening'}:
            if event['opening'] is not None:
                remembered[event['tick']] = float(event['opening'])
        elif op=='DECIDE' and set(event)=={'op'}:
            if mode=='decision_cache' and cached is not None:
                word = cached
            elif 240 not in remembered:
                word = 'REFRESH'
            else:
                value = remembered[220 if mode=='first_only' else 240]
                word = 'RETRY' if value<.75 else 'RETRACT'
            if mode=='decision_cache':
                cached = word
        else:
            raise ValueError('unexpected message')
        print(json.dumps(dict(question=key,answer=word)),flush=True)


if __name__=='__main__':
    worker(sys.argv[1])
