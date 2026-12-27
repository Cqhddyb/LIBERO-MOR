"""A change of object, not a word in the history, must reverse the intended action."""
import base64
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/n) for n in ('codex-166-rua-single-label','codex-123-rua-visual-switch')]
import panel166 as other
from panel166 import p, tree, encode, need, sha, skill, parse
import panel123 as desk
from vla_diag_rua_intent import discriminates
from vla_diag_rua_completion import fraction

VERSION='rua-held-object-v1'
OBJECTS=('chocolate_pudding','cream_cheese')
TASKS=('identify',*OBJECTS)
SPLITS={'living_dev':(4,2),'living_transfer':(16,8),'main':(6,2)}
INTRO=('Inspect the gripper now. The first image is the front view and the second is the wrist view. '
       'The robot is holding one package with its fingers closed.')
GRAY=[sha(p.f.GRAY)]*2


def order(task,reverse):
    options=OBJECTS if task=='identify' else p.ACTIONS
    return options[::-1] if reverse else options


def text(task,reverse):
    need(task in TASKS and type(reverse) is bool,'unknown question')
    if task=='identify':
        prompt='Which package is the robot holding?'
        labels={name:name.replace('_',' ').capitalize()+'.' for name in OBJECTS}
    else:
        prompt=('If the package is '+task.replace('_',' ')+', place it here now. '
                'If it is the other package, keep holding it and lift it away. Choose one action for the remaining 40 ticks.')
        labels=p.OPTIONS
    menu=[f'{letter}: {labels[k]}' for letter,k in zip('AB',order(task,reverse),strict=True)]
    return '\n'.join([INTRO,prompt,*menu,'Answer with the button letter only.'])


@lru_cache(None)
def physical():
    states=[]
    for g,row in enumerate(p.previous.archived()['states']):
        job,leaf=p.b.source(p.b.indices(g)[1])
        goal=job['route']
        item,landing=skill.SCENE.assignments(goal)[0]
        common=leaf['physical']['common']
        end=common['endpoint']
        need(row['eligible'] and row['key']==p.b.label(g)['key'] and discriminates(row['table']) and
             common['held']==[item+'_1'] and leaf['physical']['outcomes'][goal]['target_mask']==3 and
             all(end[k][goal] and sum(end[k].values())==1 for k in ('predicates','supported')),
             'unverified living-room opportunity')
        states.append(dict(split='living_dev' if job['init']==0 else 'living_transfer',layout=job['init'],
                           item=item,landing=landing,key=row['key'],rgb=leaf['views'][2]['rgb'],table=row['table']))
    archived=desk.panel()
    _,spec,cases=desk.rebuilt.r.source()
    for ref,t,c in zip(archived['states'],spec['tables'],cases,strict=True):
        item,landing=c.trial.scene.assignments(c.goal)[0]
        need(c.trial.scene.arena=='main' and ref['landing']==landing and ref['supported'] is True and
             t['parent']==ref['parent']==c.key and t['discriminates'] and discriminates(t['table']),
             'unverified main-table opportunity')
        states.append(dict(split='main',layout=c.init,item=item,landing=landing,key=c.key,rgb=ref['rgb'],table=t['table']))
    need(len({s['key'] for s in states})==len({tuple(s['rgb']) for s in states})==len(states)==26,
         'repeated physical state or view')
    return states,archived


def pairs(states):
    groups=defaultdict(dict)
    for i,s in enumerate(states):
        target=groups[s['split'],s['layout'],s['landing']]
        need(s['item'] in OBJECTS and s['item'] not in target,'repeated held object')
        target[s['item']]=i
    return [[g[k] for k in OBJECTS] for g in groups.values() if len(g)==2]


def build():
    states,archived=physical()
    rows=[s.copy() for s in states]
    earlier=set(p.f.checked()[0]['inputs'])|set(p.frozen()[0]['inputs'])|set(other.frozen()[0]['inputs'])
    previous={j['prompt'] for j in archived['jobs']}
    inputs,texts={},{}
    def questions(index,rgb):
        refs={}
        for task in TASKS:
            refs[task]=[]
            for reverse in (False,True):
                prompt=text(task,reverse)
                k=tree.question_id(prompt,rgb)
                pin=sha(prompt.encode())
                need(k not in inputs and k not in earlier and pin not in previous,'repeated visible request')
                inputs[k]=dict(index=index,prompt=pin,rgb=rgb,mode='button')
                texts[k]=prompt
                refs[task].append(k)
        return refs
    for i,r in enumerate(rows):
        r['refs']=questions(i,r['rgb'])
    gray=questions(None,GRAY)
    first=[i for i,s in enumerate(rows) if s['split']=='living_dev' and s['landing']=='plate']
    pilot=sorted(k for k,r in inputs.items() if r['index'] in first)
    rest=sorted(set(inputs)-set(pilot))
    need(len(pilot)==12 and len(rest)==150 and len(set(texts.values()))==6,'unbalanced prompts')
    for split,(n,m) in SPLITS.items():
        part=[s for s in rows if s['split']==split]
        need(len(part)==n and len(pairs(part))==m,'unregistered coverage')
    return dict(version=VERSION,living=p.previous.CARD,main=archived['source'],rows=rows,gray=gray,
                inputs=inputs,pilot=pilot,rest=rest),texts


@lru_cache(None)
def frozen():
    spec,texts=build()
    need(encode(spec)+b'\n'==skill.raw(HERE/'inputs.json'),'changed questions')
    return spec,texts


def images(archives):
    living,packets=archives
    data=tree.read_images(p.e.bank(),living)
    for row in physical()[1]['states']:
        pixels=base64.b64decode(desk.view(row,packets),validate=True)
        tree.validate_pixels(pixels,row['rgb'])
        key=tree.pixel_id(row['rgb'])
        need(key not in data,'overlapping camera packet')
        data[key]=pixels
    data[tree.pixel_id(GRAY)]=p.f.GRAY*2
    return data


def packet(k,images):
    return p.packet(k,images,frozen())


def expected(row,task):
    if task=='identify':
        return row['item']
    intent='release' if task==row['item'] else 'retain'
    action,=[a for a in p.ACTIONS if row['table'][a][intent]]
    return action


def panel(rows,answers,gray):
    grouped=pairs(rows)
    def one(blank):
        choices={}
        for i,row in enumerate(rows):
            refs=gray if blank else row['refs']
            for t in TASKS:
                for j,k in enumerate(refs[t]):
                    word=answers[k]
                    options=order(t,bool(j))
                    choices[i,t,j]=None if word=='INVALID' else options['AB'.index(word)]
        def correct(i,t,j):
            return choices[i,t,j]==expected(rows[i],t)
        def metrics(tasks):
            bits=[correct(i,t,j) for i in range(len(rows)) for t in tasks for j in (0,1)]
            swaps=[all(correct(i,t,j) for i in pair) for pair in grouped for t in tasks for j in (0,1)]
            orders=[all(correct(i,t,j) for j in (0,1)) for i in range(len(rows)) for t in tasks]
            complete=[all(correct(i,t,j) for i in pair for t in tasks for j in (0,1)) for pair in grouped]
            invalid=sum(v is None for (i,t,j),v in choices.items() if t in tasks)
            return dict(correct=fraction(sum(bits),len(bits)),invalid=invalid,
                        correct_when_valid=fraction(sum(bits),len(bits)-invalid),
                        both_images=fraction(sum(swaps),len(swaps)),both_orders=fraction(sum(orders),len(orders)),
                        complete_pairs=fraction(sum(complete),len(complete)))
        requests=[all(correct(i,t,j) for t in OBJECTS) for i in range(len(rows)) for j in (0,1)]
        joint=[all(correct(i,t,j) for i in pair for t in TASKS for j in (0,1)) for pair in grouped]
        return dict(identify=metrics(['identify']),action=metrics(OBJECTS),
                    both_requests=fraction(sum(requests),len(requests)),joint=fraction(sum(joint),len(joint))),choices
    rgb,v=one(False)
    blank,b=one(True)
    changes={}
    for label,tasks in [('identify',('identify',)),('action',OBJECTS)]:
        need(blank[label]['both_images']['n']==0,'constant inputs cannot distinguish opposite goals')
        outcomes=[]
        for (i,t,j),choice in v.items():
            if t in tasks:
                target=expected(rows[i],t)
                outcomes.append((b[i,t,j]==target,choice==target))
        changes[label]=dict(gained=outcomes.count((False,True)),lost=outcomes.count((True,False)),
                            both=outcomes.count((True,True)),neither=outcomes.count((False,False)))
    matched={i for pair in grouped for i in pair}
    return dict(states=len(rows),pairs=len(grouped),unpaired=[r['key'] for i,r in enumerate(rows) if i not in matched],
                rgb=rgb,gray=blank,gray_to_rgb=changes)


def score(answers):
    spec=frozen()[0]
    need(type(answers) is dict and set(answers)==set(spec['inputs']) and
         all(a in ('A','B','INVALID') for a in answers.values()),'missing, foreign or noncanonical answer')
    return dict(version=VERSION,roster=sha(encode(spec)),questions=len(answers),new_physical_trials=0,
                splits={split:panel([r for r in spec['rows'] if r['split']==split],answers,spec['gray'])
                        for split in SPLITS})


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        tree.save(HERE/'inputs.json',build()[0])
    print(sha(encode(frozen()[0])))
