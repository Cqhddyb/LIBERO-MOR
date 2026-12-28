"""Hold the sentence fixed and change the package in a verified, nontrivial physical fork."""
from functools import lru_cache
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/n) for n in ('codex-180-rua-tray-opposite-intents','codex-168-rua-held-object')]
import card180 as physical
from bank180 import PLAN, live, locked
from exam176 import wire, model
from freeze179 import records
import panel168 as base
from panel168 import encode, need, parse, sha, skill, tree

VERSION = 'tray-held-package-181-v1'
PHYSICAL = 'cf131fcc6e1bcffc08f8e001ebc3fbb9a808373230a3984c60172bfdd09550a0'
SPLITS = {'kitchen_dev':(4,2),'study_dev':(4,2),'kitchen_transfer':(14,6),'study_transfer':(14,6)}


def build():
    report = physical.archived()
    need(sha(encode(report)+b'\n')==PHYSICAL,'unrecognized forks')
    prior,phrases = base.frozen()
    rows,inputs,texts = [],{},{}
    gray = prior['gray']
    for s,r in zip(locked()['states'],report['states'],strict=True):
        need(s['key']==r['key'] and s['slot']==len(rows) and r['visual'] and base.discriminates(r['table']),
             'unverified opportunity')
        split = s['room']+('_transfer' if s['layout'] else '_dev')
        row = {k:r[k] for k in ('key','layout','item','landing','table')}
        refs = {}
        for task in base.TASKS:
            refs[task] = []
            for j,old in enumerate(gray[task]):
                prompt = base.text(task,bool(j))
                need(prompt==phrases[old] and old==tree.question_id(prompt,base.GRAY),'changed wording')
                k = tree.question_id(prompt,s['rgb'])
                need(k not in inputs and k not in prior['inputs'],'repeated RGB question')
                inputs[k] = dict(index=len(rows),rgb=s['rgb'],prompt=sha(prompt.encode()),mode='button')
                texts[k] = prompt
                refs[task].append(k)
        rows.append(dict(row,split=split,refs=refs))
    first = [i for i,r in enumerate(rows) if r['split']=='kitchen_dev' and r['landing']=='plate']
    pilot = sorted(k for k,q in inputs.items() if q['index'] in first)
    rest = sorted(set(inputs)-set(pilot))
    controls = sorted(k for keys in gray.values() for k in keys)
    for k in controls:
        inputs[k],texts[k] = prior['inputs'][k],phrases[k]
    need(first==[0,3] and len(pilot)==12 and len(rest)==204 and len(inputs)==222 and
         set(inputs).intersection(prior['inputs'])==set(controls) and len(set(texts.values()))==6,
         'unexpected overlap or partition')
    for split,counts in SPLITS.items():
        group = [r for r in rows if r['split']==split]
        need((len(group),len(base.pairs(group)))==counts,'wrong split')
    for part in ('dev','transfer'):
        mapping = [(i,r) for i,r in enumerate(rows) if r['split'].endswith('_'+part)]
        pairs = [[mapping[i][0] for i in pair] for pair in base.pairs([r for _,r in mapping])]
        need(pairs==report[part]['visual_pairs'],'changing workspace or dropping pairs')
    return dict(version=VERSION,physical=PHYSICAL,rows=rows,inputs=inputs,gray=gray,
                pilot=pilot,rest=rest,controls=controls),texts


@lru_cache(None)
def frozen():
    spec,texts = build()
    need(encode(spec)+b'\n'==skill.raw(HERE/'inputs.json'),'changed roster')
    return spec,texts


def images(root):
    """Only original step-240 packets. Strip metadata before constructing any worker request."""
    data = {tree.pixel_id(base.GRAY):base.p.f.GRAY*2}
    for s in locked()['states']:
        i = s['index']
        source = records()[i]
        d = source['queries'][2]
        raw = (root/f'{i:02d}.bin').read_bytes()
        need(sha(raw)==d['legacy'] and sha(model.packet(raw))==d['reply']['query'],'source packet mismatch')
        _,_,views = wire.unpack(raw)
        meta = PLAN[i].meta(live.words(source['row'])[:2],s['branches']['direct']['proof']['opening'])
        need(s['request']==source['row']['key']==PLAN[i].key and json.loads(raw)['meta']==meta and
             live.rgb_pins(views)==s['rgb']==d['rgb'],'wrong history, aperture or cameras')
        pixels = views.tobytes()
        tree.validate_pixels(pixels,s['rgb'])
        data[tree.pixel_id(s['rgb'])] = pixels
    need(len(data)==37,'repeated view')
    return data


def packet(k,data):
    return base.p.packet(k,data,frozen())


def score(answers):
    spec,_ = frozen()
    need(type(answers) is dict and set(answers)==set(spec['inputs']) and
         all(v in ('A','B','INVALID') for v in answers.values()),'invalid answer set')
    splits = {k:base.panel([r for r in spec['rows'] if r['split']==k],answers,spec['gray']) for k in SPLITS}
    # The split key includes the room, even in this pooled view.
    transfer = base.panel([r for r in spec['rows'] if r['split'].endswith('_transfer')],answers,spec['gray'])
    return dict(version=VERSION,roster=sha(encode(spec)),rgb_questions=216,gray_questions=6,
                new_physical_trials=0,splits=splits,transfer=transfer)


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        tree.save(HERE/'inputs.json',build()[0])
    print(sha(encode(frozen()[0])))
