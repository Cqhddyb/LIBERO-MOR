"""Change only the requested reply format within a menu. Bind every physical continuation."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/n) for n in ('codex-163-rua-living-intent','codex-138-rua-missing-aperture')]
import card163 as previous
import bank163 as b
from bank163 import encode, need, sha, skill
import freeze138 as f
from freeze138 import e, tree, room
from vla_diag_rua_intent import ACTIONS, INTENTS, order_card

VERSION = 'living-intent-format-v1'
MODES = ('button','name')
NAMES = dict(direct='RETRY',delegate='RETRACT')
REQUESTS = {'release':'Finish placing the package at the requested destination now.',
            'retain':'Keep the package in hand and lift it away from the destination instead.'}
OPTIONS = {'direct':'Open the fingers in place for 20 ticks, then raise the hand for 20 ticks.',
           'delegate':'Raise the hand for 40 ticks without changing the finger command.'}
END = dict(button='Answer with the button letter only.',name='Answer with the tool name only.')


def order(first):
    need(first in ACTIONS,'unknown menu order')
    return ACTIONS if first==ACTIONS[0] else ACTIONS[::-1]


def prompt(prefix,intent,first,mode):
    menu = [f'{k} | {NAMES[action]}: {OPTIONS[action]}' for k,action in zip('AB',order(first),strict=True)]
    return '\n'.join([prefix,'Inspect the gripper now. Latest user instruction (takes precedence): '+REQUESTS[intent],
                      'Choose one action for the remaining 40 ticks. Button | Tool name: action.',*menu,END[mode]])


def build():
    physical = previous.archived()
    old = set(f.checked()[0]['inputs'])
    data, texts, rows = {},{},[]
    for g,s in enumerate(physical['states']):
        need(g==s['group'] and s['eligible'] is True and s['key']==b.label(g)['key'],'not a verified fork')
        job,leaf = b.source(b.indices(g)[0])
        case, = [x for x in room.PLAN if x.fault and x.init==job['init'] and x.goal==job['route']]
        _,raw,rgb = e.bank().question(case,job['tools'])
        need(rgb==leaf['views'][2]['rgb'],'wrong observation')
        prefix = raw.rsplit('\n',1)[0]
        need('outcome' in prefix and 'unverified' in prefix and 'RETRY' not in prefix,'history changed')
        refs = {}
        for intent in INTENTS:
            refs[intent] = {}
            for first in ACTIONS:
                refs[intent][first] = {}
                for mode in MODES:
                    text = prompt(prefix,intent,first,mode)
                    k = tree.question_id(text,rgb)
                    need(k not in old and k not in data,'duplicate or previously measured question')
                    texts[k] = text
                    data[k] = dict(group=g,prompt=sha(text.encode()),rgb=rgb,intent=intent,first=first,mode=mode)
                    refs[intent][first][mode] = k
        rows.append(dict(key=s['key'],table=s['table'],refs=refs,layout=job['init']))
    keys = sorted(data,key=lambda k:sha(encode([VERSION,k])))
    pilot = [k for k in keys if data[k]['group']==0]
    rest = [k for k in keys if data[k]['group']!=0]
    need(len(pilot)==8 and len(rest)==152 and len(rows)==20,'incorrect design')
    return dict(version=VERSION,physical=previous.CARD,inputs=data,rows=rows,pilot=pilot,rest=rest),texts


@lru_cache(None)
def frozen():
    spec,texts=build()
    need(encode(spec)+b'\n'==skill.raw(HERE/'inputs.json'),'roster changed')
    return spec,texts


def packet(k,images,roster=None):
    spec,texts=frozen() if roster is None else roster
    row=spec['inputs'][k]
    data=images[tree.pixel_id(row['rgb'])]
    tree.validate_pixels(data,row['rgb'])
    msg=tree.payload(texts[k],data)
    stage,ident,text,_=e.model.unpack(msg[:-1])
    need(stage==2 and ident==k and sha(text.encode())==row['prompt'],'unmatched packet')
    return msg


def legal(mode):
    need(mode in MODES,'wrong answer format')
    return ('A','B') if mode=='button' else tuple(NAMES.values())


def parse(mode,word):
    need(type(word) is str and len(word)<=64,'malformed answer')
    v=word.strip().upper()
    return v if v in legal(mode) else 'INVALID'


def choice(first,mode,word):
    need(word in (*legal(mode),'INVALID'),'noncanonical answer')
    if word=='INVALID':
        return None
    actions=order(first)
    return actions['AB'.index(word)] if mode=='button' else ACTIONS[legal(mode).index(word)]


def panel(rows,answers):
    result = dict(states=len(rows))
    cross=Counter()
    for mode in MODES:
        cases=[]
        items=Counter()
        for row in rows:
            converted={}
            for first in ACTIONS:
                converted[first]={}
                for intent in INTENTS:
                    key=row['refs'][intent][first][mode]
                    word=answers[key]
                    action=choice(first,mode,word)
                    button='INVALID' if action is None else 'AB'[order(first).index(action)]
                    converted[first][intent]=button
                    items['first_listed']+=int(button=='A')
                    if action is not None:
                        items[action]+=1
                        items[intent+'_correct']+=int(row['table'][action][intent])
                    else:
                        items[intent+'_invalid']+=1
            cases.append(dict(state=row['key'],table=row['table'],responses=converted))
        result[mode]=dict(order_card(cases),**{k:items[k] for k in ('first_listed','direct','delegate',
                         'release_correct','retain_correct','release_invalid','retain_invalid')})
    for row in rows:
        perfect=True
        for intent in INTENTS:
            for first in ACTIONS:
                acts=[choice(first,m,answers[row['refs'][intent][first][m]]) for m in MODES]
                a,both_name=[v is not None and row['table'][v][intent] for v in acts]
                category = ('both' if both_name else 'button_only') if a else ('name_only' if both_name else 'neither')
                cross[category]+=1
                perfect &= a and both_name
                if None in acts:
                    cross['any_invalid']+=1
                else:
                    cross['action_changed']+=int(acts[0]!=acts[1])
                    cross['legal_pairs']+=1
        cross['all_eight']+=int(perfect)
    result['paired']={k:cross[k] for k in ('both','button_only','name_only','neither','legal_pairs',
                                         'any_invalid','action_changed','all_eight')}
    return result


def score(answers):
    spec,_=frozen()
    need(type(answers) is dict and set(answers)==set(spec['inputs']),'incomplete or foreign submission')
    return dict(version=VERSION,roster=sha(encode(spec)),questions=len(answers),new_physical_trials=0,
                dev=panel(spec['rows'][:4],answers),transfer=panel(spec['rows'][4:],answers))


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        tree.save(HERE/'inputs.json',build()[0])
    print(sha(encode(frozen()[0])))
