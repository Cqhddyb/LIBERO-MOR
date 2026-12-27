"""Cross only the two displayed historical tool requests, never the physical trajectory or goal."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-154-rua-report-alignment'))
import align154 as earlier
from align154 import e, encode, need, observer, sha, skill, tree
from freeze135 import tools

VERSION = 'rua-terminal-log-2x2-v1'
NOTICE = 'Audit note: the displayed pickup and destination requests may be inaccurate.'
ARMS = ('MM', 'MX', 'XM', 'XX')  # relative to the final user request, not the actual route
SOURCE = '749ebbec86fa04dae92a8845b993946be0a2ef5ea06f999d333a25dd5ab13a91'


def change(original, history, goal, arm):
    need(arm in ARMS and goal in observer.f.GOALS and len(history) == 3, 'wrong log intervention')
    lines = original.split('\n')
    old = 'Tools requested: '+', '.join(history)
    need(lines.count(old) == 1 and original.count('Tools requested:') == 1 and NOTICE not in original,
         'unexpected history field')
    dest = ''.join(w if flag == 'M' else alphabet[1-alphabet.index(w)]
                   for flag, w, alphabet in zip(arm, goal, ('ab', 'pr'), strict=True))
    shown = tools(dest)+[history[2]]
    return original.replace(old, NOTICE+'\nTools requested: '+', '.join(shown))


@lru_cache(None)
def build():
    prior = earlier.check()
    need(sha(encode(prior)+b'\n') == SOURCE, 'unverified parent')
    bank = e.bank()
    old = observer.f.old.known_prompts()
    old.update(v['prompt'] for v in observer.f.checked()['inputs'].values())
    rows, inputs, texts = [], {}, {}
    items = [item for split in ('dev','transfer') for item in prior[split]['rows']['8b']]
    for case, item in zip(e.room.PLAN, items, strict=True):
        words = tools(item['actual'])+[item['suffix']]
        previous, original, rgb = bank.question(case, words)
        need(item['condition'] == case.key and item['goal'] == case.goal and item['layout'] == case.init and
             previous == item['original_question'] and item['rgb'] == tree.pixel_id(rgb), 'wrong online condition')
        old.add(sha(original.encode()))
        by_arm = {}
        for arm in ARMS:
            text = change(original, words, case.goal, arm)
            key = tree.question_id(text, rgb)
            q = dict(prompt=sha(text.encode()), rgb=rgb)
            need(inputs.setdefault(key, q) == q and texts.setdefault(key, text) == text, 'question collision')
            by_arm[arm] = key
        need(len(set(by_arm.values())) == 4, 'collapsed crossing')
        rows.append(dict(condition=case.key, layout=case.init, goal=case.goal, actual=item['actual'],
                         motion=item['motion'], original=previous, strict=item['strict'], questions=by_arm))
    need(len(rows) == 40 and len(set(row['condition'] for row in rows)) == 40 and
         [row['layout'] for row in rows] == [i//8 for i in range(40)], 'missing layout')
    need(old.isdisjoint(v['prompt'] for v in inputs.values()), 'existing prompt')
    pilot = set(rows[0]['questions'].values())
    rank = lambda k: sha((VERSION+k).encode())
    return dict(version=VERSION, source=SOURCE, rows=rows, inputs=inputs,
                pilot=sorted(pilot, key=rank), rest=sorted(set(inputs)-pilot, key=rank)), texts


@lru_cache(None)
def checked():
    spec = build()[0]
    need(encode(spec)+b'\n' == skill.raw(HERE/'inputs.json'), 'roster drift')
    return spec


def packet(key, images):
    q = checked()['inputs'][key]
    raw = images[tree.pixel_id(q['rgb'])]
    tree.validate_pixels(raw, q['rgb'])
    line = tree.payload(build()[1][key], raw)
    stage, k, text, _ = e.model.unpack(line[:-1])
    need(stage == 3 and k == key and sha(text.encode()) == q['prompt'], 'wrong visible question')
    return line


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze', action='store_true')
    args = parser.parse_args()
    if args.freeze:
        tree.save(HERE/'inputs.json', build()[0])
    doc = checked()
    print(len(doc['pilot']), len(doc['rest']), sha(encode(doc)+b'\n'))
