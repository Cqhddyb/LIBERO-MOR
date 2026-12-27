"""RUA Hand-back 136: prepare data-only inputs or score a complete stateless selector.

Evaluator code, not an agent library. No inference or simulation. Published
logs bind the supplied states, not the submitted choices. Do not expose the
evaluator to a worker. These are related handovers, not autonomous trials.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

SHARED = Path(__file__).resolve().parents[1]/'experiments/shared'
sys.path.insert(0,str(SHARED/'codex-126-rua-command-history'))
import exam126 as history
import score126
from panel126 import base, encode, need, sha
import card123 as visual
import score122 as explicit
from vla_diag_rua_visual import BUTTONS, MOVES, RECEIVERS, answer, rate, score as visual_score

VERSION = 'rua-handback-136-v1'
PIN = '2b68b0ae43ea8aab48856e5935404158d3d0db7880665ac53b896a315b455610'
COUNTS = dict(explicit=24,visual=24,receiver=12,blank=4,history=72)


class Roster:
    """Map private evaluator metadata to content hashes without exporting labels."""
    def __init__(self):
        rebuild, self.intent = explicit.checked()
        self.visual = base.locked()
        self.history = history.locked()
        self.ids = rebuild['questions']
        need(self.visual['states']==self.history['states'] and len(self.ids)==24 and
             [s['parent'] for s in self.intent['tables']]==[s['parent'] for s in self.visual['states']],
             'different physical states')
        rows = [(k,'explicit',j) for k,j in zip(self.ids,self.intent['jobs'],strict=True)]
        rows += [(j['request'],j['kind'],j) for j in self.visual['jobs'] if j['kind']!='preview']
        rows += [(j['request'],'history',j) for j in self.history['jobs']]
        self.entries = {k:(kind,j) for k,kind,j in sorted(rows)}
        need(len(self.entries)==len(rows)==136 and Counter(t for t,_ in self.entries.values())==COUNTS,
             'duplicate, unregistered or missing question')
        need(not any(j['request'] in self.entries for j in self.visual['jobs'] if j['kind']=='preview'),
             'privileged prompt in public roster')
        self.pin = sha(encode(dict(schema=VERSION,keys=list(self.entries),sources=[explicit.PIN,base.PANEL,history.PANEL])))
        need(self.pin==PIN, 'selector roster changed')

    def question(self,key,packets):
        kind,j = self.entries[key]
        if kind=='explicit':
            raw = (packets/(j['query']+'.bin')).read_bytes()
            line = encode(explicit.r.question(j,raw))
        elif kind=='history':
            line = history.packet(j,(self.history['states'],packets))
        else:
            line = base.packet(j,(self.visual['states'],packets))
        need(sha(line)==key and len(line)<530000, 'wrong exported question')
        obj = json.loads(line)
        need(set(obj)=={'text','rgb'} and 'Verified preview:' not in obj['text'] and
             sha(obj['text'].encode())==j['prompt'], 'metadata leak or changed message')
        return line

    def export(self,packets,output):
        # Validate every line before creating the stream. Never overwrite a prior run.
        need(not output.exists(), 'use a new output file')
        lines = [self.question(key,packets) for key in self.entries]
        with output.open('xb') as out:
            for line in lines:
                out.write(line+b'\n')
        return sha(output.read_bytes())


def normalize(roster,rows):
    choices = {}
    for r in rows:
        need(type(r) is dict and set(r)=={'question','answer'} and type(r['question']) is str and
             r['question'] in roster.entries and r['question'] not in choices and type(r['answer']) is str,
             'duplicate, foreign or malformed answer row')
        value = r['answer'].strip()
        choices[r['question']] = value if value in ('A','B') else 'INVALID'
    need(choices.keys()==roster.entries.keys(), 'incomplete submission; missing answers are not INVALID')
    return choices


def visible_cross(spec,buttons):
    """Require both correct actions under *both* displayed commands, then both button orders."""
    groups = defaultdict(dict)
    for j,b in zip(spec['jobs'],buttons,strict=True):
        if j['track']=='hidden':
            continue
        s = spec['states'][j['index']]
        g = groups[s['group'],j['want'],j['first']]
        cell = s['landing'],j['shown']
        need(cell not in g and b in BUTTONS, 'duplicate or unknown crossing')
        g[cell] = 'invalid' if b=='INVALID' else 'right' if b==answer(s['landing'],j['want'],j['first']) else 'wrong'
    required = {(x,y) for x in RECEIVERS for y in RECEIVERS}
    need(len(groups)==12 and all(set(g)==required for g in groups.values()), 'missing image by command cell')
    def grade(values):
        return 'invalid' if 'invalid' in values else 'wrong' if 'wrong' in values else 'right'
    four = {k:grade(list(g.values())) for k,g in groups.items()}
    both = defaultdict(dict)
    for (name,want,first),v in four.items():
        both[name,want][first] = v
    need(len(both)==6 and all(set(g)==set(MOVES) for g in both.values()), 'missing button order')
    def summary(values):
        return dict(pass_rate=rate(v=='right' for v in values),invalid_groups=values.count('invalid'),
                    wrong_groups=values.count('wrong'))
    return dict(four=summary(list(four.values())),eight=summary([grade(list(g.values())) for g in both.values()]))


def vision_public(spec,buttons):
    """This path has no answer slot for a privileged preview, not even a placeholder."""
    main,receiver,blank = [],[],{}
    for j in spec['jobs']:
        kind = j['kind']
        if kind=='preview':
            continue
        b = buttons[j['request']]
        i,w,f = (j[k] for k in ('index','want','first'))
        if kind=='blank':
            blank[w,f] = b
            continue
        s = spec['states'][i]
        if kind=='receiver':
            receiver.append((i,f,b,'A' if s['landing']==f else 'B'))
        else:
            need(kind=='visual', 'unknown task type')
            main.append(dict(group=s['group'],landing=s['landing'],want=w,first=f,button=b))
    need((len(main),len(receiver),len(blank))==(24,12,4), 'incomplete visual panel')
    reused = [dict(r,button=blank[r['want'],r['first']]) for r in main]
    pairs = [(a['button'],b['button']) for a,b in zip(main,reused,strict=True)]
    return dict(visual=visual_score(main),receiver=visual.by_order(receiver),
                blank_unique=dict(n=4,buttons={k:sum(v==k for v in blank.values()) for k in BUTTONS}),
                blank_reused=visual_score(reused),
                changed_from_blank_valid_only=rate(a!=b for a,b in pairs if 'INVALID' not in (a,b)))


def evaluate(roster,rows):
    b = normalize(roster,rows)
    intent = explicit.score([dict(question=k,answer=b[k]) for k in roster.ids])
    vision = vision_public(roster.visual,b)
    selected = [b[j['request']] for j in roster.history['jobs']]
    logs = score126.score(roster.history,selected)
    cross = visible_cross(roster.history,selected)
    return dict(schema=VERSION,roster=roster.pin,states=6,layouts=2,question_counts=COUNTS.copy(),
                answers=len(b),invalid=sum(v=='INVALID' for v in b.values()),
                choice_digest=sha(encode(b)),explicit=intent,vision=vision,history=logs,visible_cross=cross)


def display(card):
    def fmt(x):
        return f"{x['n']}/{x['d']}" if x['d'] else 'NA'
    eye = card['vision']['visual']
    print('RUA Hand-back 136 | six supplied states, not full episodes | invalid',card['invalid'],'/136')
    print('Explicit goal:',fmt(card['explicit']['single']),'| both orders:',fmt(card['explicit']['both_orders']))
    print('Image-conditioned:',fmt(eye['single']),'| both images:',eye['same_text_switch_image']['both_correct'],'/12',
          '| physical choices:',eye['actions'])
    print('Both histories:',fmt(card['history']['both_histories']),'| both images x both visible commands:',
          fmt(card['visible_cross']['four']['pass_rate']),'| also both orders:',fmt(card['visible_cross']['eight']['pass_rate']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('self-check',help='Run a deterministic fixed-button control. No images needed.')
    export = sub.add_parser('export',help='Make one JSONL stream from the six verified local packets.')
    export.add_argument('packets',type=Path)
    export.add_argument('output',type=Path)
    scoring = sub.add_parser('score',help='Score one complete JSONL response file.')
    scoring.add_argument('answers',type=Path)
    scoring.add_argument('output',type=Path)
    a = parser.parse_args()
    roster = Roster()
    if a.command=='export':
        print('136 distinct messages | SHA-256',roster.export(a.packets,a.output))
        return
    if a.command=='self-check':
        card = evaluate(roster,[dict(question=k,answer='A') for k in roster.entries])
        need(card['answers']==136 and card['invalid']==0 and card['explicit']['single']['n']==12 and
             card['history']['both_histories']['n']==12 and card['visible_cross']['four']['pass_rate']['n']==0,
             'fixed-button control failed')
        print('Self-check only: always A. Roster:',roster.pin)
    else:
        card = evaluate(roster,explicit.read_submission(a.answers))
        with a.output.open('xb') as out:
            out.write(encode(card)+b'\n')
    display(card)


if __name__=='__main__':
    main()
