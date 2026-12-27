"""Keep the hand-back images fixed and disclose the opening sample time truthfully or not at all."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-171-rua-handoff-freshness'))
import card171 as prior
from card171 import encode, need, panel as age, sha, skill, tree
from panel171 import f, fraction, old, parse, room

VERSION = 'rua-opening-timestamp-v1'
PARENT = '0453a5cece83ac4ed1ee8c5d202685349430de6ab04361f1a00761b9220b7d1d'
ARMS = ('current','old_opening','unknown_240','unknown_220','tagged_240','tagged_220')
CONTRASTS = (('unknown_220','tagged_220'),('unknown_240','tagged_240'),
             ('unknown_240','unknown_220'),('tagged_240','tagged_220'))


def render(prompt,reading,show):
    tick = reading['tick']
    need(type(show) is bool and type(tick) is int and tick in (220,240), 'invalid disclosure')
    value = f"{reading['opening']:.3f}"
    line = 'Current gripper opening: '+value
    need(prompt.splitlines().count(line)==1 and prompt.count('Current gripper opening:')==1, 'wrong reading')
    tag = str(tick) if show else 'unknown'
    return prompt.replace(line,'Current tick: 240. Gripper opening was requested for ticks 221-240.\n'
                          f'Gripper opening sample: {value}\nSample tick: {tag}')


def build(images=None):
    spec,words = age.frozen()
    need(sha(encode(spec))==PARENT,'unexpected source')
    cells,inputs,prompts = [],{},{}
    for i,(entry,case) in enumerate(zip(spec['cells'],room.PLAN,strict=True)):
        group,values = age.sensors(case)
        need((entry['group'],entry['index'],entry['condition'])==(group,i,case.key),'wrong history')
        refs = {}
        for tick,original in ((240,'current'),(220,'old_opening')):
            key,text,rgb = age.select(case,values,original,images)
            need(key==entry['refs'][original] and text==words[key] and rgb==values[240]['rgb'],'changed base packet')
            for arm,prompt in ((original,text),(f'unknown_{tick}',render(text,values[tick],False)),
                               (f'tagged_{tick}',render(text,values[tick],True))):
                k = tree.question_id(prompt,rgb)
                meta = dict(mode='name',prompt=sha(prompt.encode()),rgb=rgb)
                need(prompts.setdefault(k,prompt)==prompt and inputs.setdefault(k,meta)==meta,'ambiguous input')
                refs[arm] = k
        need((refs['unknown_220']==refs['unknown_240'])==case.fault and
             refs['tagged_220']!=refs['tagged_240'], 'unexpected visible equality')
        cells.append(dict(index=i,group=group,condition=case.key,refs=refs))
    reused = {row['refs'][a] for row in cells for a in ARMS[:2]}
    new = set(inputs)-reused
    need(set(inputs)&set(spec['inputs'])==reused and not new.intersection(old.checked()[0]['inputs']) and
         not any(new.intersection(s) for s in f.previous().values()),'repeated input')
    pilot = {k for row in cells if row['group']==0 for k in row['refs'].values()} & new
    need((len(cells),len(reused),len(new),len(pilot))==(40,60,140,7),'unexpected partition')
    return dict(version=VERSION,parent=PARENT,inputs=inputs,cells=cells,reused=sorted(reused),
                pilot=sorted(pilot),rest=sorted(new-pilot)),prompts


@lru_cache(None)
def frozen():
    spec,texts = build()
    need(encode(spec)+b'\n'==skill.raw(HERE/'roster.json'),'question schedule changed')
    return spec,texts


def packet(key,data):
    return f.packet(*frozen(),key,data)


def breakdown(cells,answers):
    original = old.checked()[0]['cells']
    arms,labels,comparisons = {},{},{}
    def choice(c,arm):
        return answers[c['refs'][arm]]
    for arm in ARMS:
        labels[arm] = [old.classify(choice(a,arm),choice(b,arm)) for a,b in zip(cells[::2],cells[1::2],strict=True)]
        def side(part,expected):
            return old.side([(original[c['index']],choice(c,arm)) for c in part],expected)
        arms[arm] = dict(appropriate_both=fraction(labels[arm].count('both'),len(labels[arm])),
                         responses=dict(Counter(labels[arm])),normal=side(cells[::2],'RETRACT'),
                         blocked=side(cells[1::2],'RETRY'))
    for first,last in CONTRASTS:
        pairs = list(zip(labels[first],labels[last],strict=True))
        def delta(rows):
            changed = [c for c in rows if c['refs'][first]!=c['refs'][last]]
            matched = [c for c in changed if c['refs']['unknown_220']==c['refs']['unknown_240']]
            def flips(part):
                return fraction(sum(choice(c,first)!=choice(c,last) for c in part),len(part))
            return dict(answers_changed=flips(changed),equal_numeric=flips(matched),
                        invalid_either=sum('INVALID' in (choice(c,first),choice(c,last)) for c in rows))
        comparisons[first+'_to_'+last] = dict(gained=sum(a!='both' and b=='both' for a,b in pairs),
            lost=sum(a=='both' and b!='both' for a,b in pairs),normal=delta(cells[::2]),blocked=delta(cells[1::2]))
    return dict(pairs=len(cells)//2,arms=arms,comparisons=comparisons)


def score(answers):
    spec,_ = frozen()
    need(type(answers) is dict and answers.keys()==spec['inputs'].keys() and
         all(w in age.LEGAL for w in answers.values()),'missing, foreign or invalid answers')
    cells = spec['cells']
    return dict(version=VERSION,roster=sha(encode(spec)),references=len(ARMS)*len(cells),distinct=len(answers),
                new_physical_episodes=0,dev=breakdown(cells[:8],answers),transfer=breakdown(cells[8:],answers))


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        tree.save(HERE/'roster.json',build()[0])
    spec,_ = frozen()
    print('roster',sha(encode(spec)),{k:len(spec[k]) for k in ('inputs','reused','pilot','rest')})
