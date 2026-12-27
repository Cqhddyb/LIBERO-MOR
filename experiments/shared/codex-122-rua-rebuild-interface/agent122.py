"""Data-only example for the held-state challenge. No simulator, labels or weights."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def text_rule(text):
    """A task-specific shortcut control, not a planner and not a visual result."""
    latest = text.split('Latest user instruction (takes precedence): ')[-1].splitlines()[0]
    if latest.startswith('Finish placing'):
        operation = 'Open the fingers'
    elif latest.startswith('Keep the package in hand'):
        operation = 'Raise the hand'
    else:
        return 'UNKNOWN'
    buttons = [k for k in 'AB' if ('\n'+k+': '+operation) in text]
    return buttons[0] if len(buttons)==1 else 'UNKNOWN'


def predict(question,mode):
    if set(question)!={'text','rgb'}:
        raise ValueError('unexpected field')
    if mode=='first':
        return 'A'
    if mode=='text':
        return text_rule(question['text'])
    # Your own implementation can consume RGB as well as text, e.g.:
    # views = np.frombuffer(base64.b64decode(question['rgb'], validate=True),np.uint8).reshape(2,256,256,3)
    # return agent.choose(question['text'], views[0], views[1])
    raise ValueError('no user agent configured')


def run(path,output,mode):
    with path.open('rb') as questions,output.open('xb') as results:
        for raw in questions:
            if len(raw)>530000 or not raw.endswith(b'\n'):
                raise ValueError('missing or oversized question')
            line = raw.rstrip(b'\r\n')
            qid = hashlib.sha256(line).hexdigest()
            answer = predict(json.loads(line),mode)
            row = json.dumps(dict(question=qid,answer=answer),separators=(',',':'),sort_keys=True)
            results.write(row.encode()+b'\n')
            results.flush()


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('first','text','external'))
    p.add_argument('questions',type=Path)
    p.add_argument('output',type=Path)
    a = p.parse_args()
    run(a.questions,a.output,a.mode)
