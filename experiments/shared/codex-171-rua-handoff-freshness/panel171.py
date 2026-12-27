"""A two-by-two observation age panel. Only public RGB and text cross the service boundary."""
from collections import Counter
from functools import lru_cache
import sys

import capture171 as capture
from capture171 import HERE, encode, need, room, sha, skill
from vla_diag_rua_freshness import Stamp, deliver
sys.path.insert(0, str(HERE.parent/'codex-138-rua-missing-aperture'))
import card138 as old
from card138 import f, tree, wire, fraction

VERSION = 'rua-handoff-freshness-v1'
CAPTURES = '4657f2223345521b503ff35b1a80468a86ca35470f332338cb666376eb026192'
AGES = {'current': (0,0), 'old_rgb': (20,0), 'old_opening': (0,20), 'old_both': (20,20)}
CONTRASTS = (('current','old_rgb'), ('current','old_opening'),
             ('old_rgb','old_both'), ('old_opening','old_both'))
LEGAL = (*wire.OPTIONS[2], 'INVALID')


@lru_cache(None)
def history():
    rows = [skill.read(HERE/'sample.json'), *skill.read(HERE/'other.json')]
    need(len(rows) == 20 and sha(encode(rows)) == CAPTURES, 'wrong capture bank')
    for g,r in enumerate(rows):
        capture.check(g,r)
    return rows


def sensors(case):
    # The order of the cases in the planner panel is not the order of the physics bank.
    g = case.init*4 + capture.source.runner.GOALS.index(case.goal)
    i = g*4 + (2 if case.fault else 0)
    job, leaf = [v[i] for v in capture.source.reference()]
    row = history()[g]
    need(row['spec']['jobs'][i%4] == job['key'] and job['route'] == case.goal and
         job['init'] == case.init and job['fault'] == case.fault and job['tools'] == f.tools(case.goal),
         'wrong physical history')
    return g, {220:row['earlier'],240:dict(tick=240, **leaf['views'][2])}


def select(case, values, arm, images=None):
    # Reject a view bound to a different route before constructing any stamps.
    need(encode(values) == encode(sensors(case)[1]), 'readings not from the registered trajectory')
    rgb_age, opening_age = AGES[arm]
    pair = values[240-rgb_age]
    fingers = values[240-opening_age]
    # Use the *actual* source ticks for stamps, independently of the expected age.
    profile = VERSION + ':front-wrist-opening'
    def observe(frame, name, data, age):
        stamp = Stamp.capture(case.key,profile,name,frame['tick'],data)
        return deliver(stamp,data,episode=case.key,profile=profile,sensor=name,tick=240,planned_age=age)
    value = observe(fingers,'opening',encode(fingers['opening']),opening_age)
    prompt = tree.host.model.prompt(case.meta(f.tools(case.goal),float(value)),'alias')
    rgb = pair['rgb']
    key = tree.question_id(prompt,rgb)
    if images is not None:
        raw = images[tree.pixel_id(rgb)]
        tree.validate_pixels(raw,rgb)
        for camera, data in zip(capture.sensor.CAMERAS,(raw[:tree.SIZE],raw[tree.SIZE:]),strict=True):
            observe(pair,camera,data,rgb_age)
    return key, prompt, rgb


def build(images=None):
    parent, texts = old.checked()
    need(sha(encode(parent)+b'\n') == old.PIN, 'wrong parent')
    cells, inputs, prompts = [],{},{}
    for i,(case,c) in enumerate(zip(room.PLAN,parent['cells'],strict=True)):
        g, values = sensors(case)
        need(c['condition'] == case.key and c['eligible'] and case.fault == bool(i%2) and
             c['hand']['prefix'] == history()[g]['spec']['prefix'], 'mismatched prefix, goal or condition')
        refs = {}
        for arm in AGES:
            key, text, rgb = select(case,values,arm,images)
            if arm == 'current':
                need(key == c['refs']['intact'] and text == texts[key], 'current request drift')
            meta = dict(mode='name',prompt=sha(text.encode()),rgb=rgb)
            need(inputs.setdefault(key,meta) == meta and prompts.setdefault(key,text) == text, 'key collision')
            refs[arm] = key
        cells.append(dict(index=i,group=g,condition=case.key,refs=refs))
    for a,b in zip(cells[::2],cells[1::2],strict=True):
        need(a['group'] == b['group'] and a['refs']['old_both'] == b['refs']['old_both'] and
             a['refs']['current'] != b['refs']['current'], 'wrong matched pair')
    reused = {c['refs']['current'] for c in cells}
    need(len(reused) == 40 and set(inputs).intersection(parent['inputs']) == reused, 'unexpected shared key')
    fresh = set(inputs) - reused
    need(not fresh.intersection(set().union(*(set(x) for x in f.previous().values()))), 'already asked')
    pilot = sorted({k for c in cells if c['group'] == 0 for k in c['refs'].values()} & fresh)
    need(pilot, 'no new pilot packets')
    return dict(version=VERSION,parent=old.PIN,ages=AGES,captures=CAPTURES,inputs=inputs,cells=cells,
                reused=sorted(reused),pilot=pilot,rest=sorted(fresh-set(pilot))), prompts


@lru_cache(None)
def frozen():
    spec, texts = build()
    need(encode(spec)+b'\n' == skill.raw(HERE/'roster.json'), 'schedule changed')
    return spec, texts


def images(archive):
    current, earlier = archive
    data = tree.read_images(f.e.bank(),current)
    for g,r in enumerate(history()):
        # Accept a private capture tree or a flat collection indexed by group.
        nested, flat = earlier/str(g)/'220.rgb', earlier/f'{g}.rgb'
        path, = [p for p in (nested,flat) if p.is_file()]
        raw = path.read_bytes()
        capture.check(g,r,raw)
        key = tree.pixel_id(r['earlier']['rgb'])
        need(data.setdefault(key,raw) == raw, 'ambiguous pixels')
    need(encode(build(data)[0]) == encode(frozen()[0]), 'delivery audit changed the schedule')
    return data


def packet(key, data):
    return f.packet(*frozen(),key,data)


def parse(mode,word):
    need(mode == 'name', 'not a tool response')
    return word if word in LEGAL else 'INVALID'


def breakdown(cells, answers):
    pairs = list(zip(cells[::2],cells[1::2],strict=True))
    original = old.checked()[0]['cells']
    arms, labels, deltas = {}, {}, {}
    def words(c,arm):
        return answers[c['refs'][arm]]
    for arm in AGES:
        labels[arm] = [old.classify(words(a,arm),words(b,arm)) for a,b in pairs]
        both = labels[arm].count('both')
        tied = sum(a['refs'][arm] == b['refs'][arm] for a,b in pairs)
        need(both <= len(pairs)-tied, 'same input cannot require two distinct deterministic choices')
        def side(part, target):
            return old.side([(original[c['index']],words(c,arm)) for c in part], target)
        arms[arm] = dict(appropriate_both=fraction(both,len(pairs)),identical_pairs=tied,
                         responses=dict(Counter(labels[arm])),normal=side(cells[::2],'RETRACT'),
                         blocked=side(cells[1::2],'RETRY'))
    for before,after in CONTRASTS:
        changes = list(zip(labels[before],labels[after],strict=True))
        deltas[before+'_to_'+after] = dict(
            visible_changed=sum(c['refs'][before]!=c['refs'][after] for c in cells),
            answers_changed=sum(words(c,before)!=words(c,after) for c in cells),
            invalid_either=sum('INVALID' in (words(c,before),words(c,after)) for c in cells),
            gained=sum(u!='both' and v=='both' for u,v in changes),
            lost=sum(u=='both' and v!='both' for u,v in changes),
            transitions=dict(Counter(u+'->'+v for u,v in changes)))
    return dict(pairs=len(pairs),arms=arms,comparisons=deltas)


def score(answers):
    spec, _ = frozen()
    need(type(answers) is dict and answers.keys()==spec['inputs'].keys() and
         all(w in LEGAL for w in answers.values()), 'missing, foreign or illegal responses')
    cells = spec['cells']
    return dict(version=VERSION,roster=sha(encode(spec)),references=4*len(cells),distinct=len(answers),
                new_physical_episodes=0,dev=breakdown(cells[:8],answers),transfer=breakdown(cells[8:],answers))


if __name__ == '__main__':
    if sys.argv[1:] == ['--freeze']:
        tree.save(HERE/'roster.json',build()[0])
    spec,_ = frozen()
    print('roster',sha(encode(spec)),{k:len(spec[k]) for k in ('inputs','reused','pilot','rest')})
