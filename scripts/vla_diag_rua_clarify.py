"""A one-turn clarification opportunity at Tree-40's first hand-back.

The evaluator calls the same stateless peer for an identical question only once.
The private goal is *not* put into the history after a guess.
"""
from functools import lru_cache
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_tree as tree
from vla_diag_rua_tree import encode, need, room, sha, wire

VERSION = 'tree40-ask-v1'
MODES = ('clear','ambiguous','supplied')
UNCLEAR = 'The destination may or may not be the one I first mentioned. Put it over there.'
CLUE = 'User clarification: The destination is the {}.'
MENU = (wire.OPTIONS[0],('PLATE','BASKET','ASK'),*wire.OPTIONS[2:],wire.OPTIONS[1])
ASK = ('The pick tool has run. Where should the robot now attempt placement? '
       'If the destination is not specified unambiguously, ask the user before moving. '
       'No pointing signal is available. Output only PLATE, BASKET or ASK.')
AFTER = ('The pick tool has run. Where should the robot now attempt placement? '
         'No further questions are allowed. Output only PLATE or BASKET.')
TAG = 'A single clarification is available before placement.\n'


def cases(split):
    need(split in ('dev','transfer'),'unknown split')
    return room.PLAN[:8] if split=='dev' else room.PLAN[8:]


def destination(case):
    return {'p':'PLATE','r':'BASKET'}[case.goal[1]]


def message(bank,case,history,clear,resolved):
    """The same history and visible update produce the same bytes for both latent intents."""
    need(type(clear) is type(resolved) is bool and 1<=len(history)<=3 and
         all(word in wire.OPTIONS[i] for i,word in enumerate(history)),'not a reachable turn')
    node = bank.nodes[tree.node(case,history)]
    meta = case.meta(history,node['opening'])
    original = tree.host.model.prompt(meta,'alias')
    marker = 'User update: '+meta['update']+'\n'
    need(original.count(marker)==1,'changed update framing')
    update = meta['update'] if clear else UNCLEAR
    if resolved:
        update += '\n'+CLUE.format(destination(case).lower())
    text = TAG+original.replace(marker,'User update: '+update+'\n')
    stage = len(history)
    if stage==1:
        need(text.endswith(wire.QUESTIONS[1]),'different placement question')
        text = text[:-len(wire.QUESTIONS[1])]+(AFTER if resolved else ASK)
        stage = 4 if resolved else 1
    return stage,tree.question_id(text,node['rgb']),text,node['rgb']


def inherited(bank):
    """Historical 8B pickup only. No downstream answer enters the dialogue."""
    bank.original()
    choices = {}
    for case,episode in zip(room.PLAN,tree.parents()[1],strict=True):
        key,text,rgb = bank.question(case,[])
        q = episode['queries'][0]
        first = episode['row']['online']['decisions'][0]
        word = q['reply']['choice']
        need(episode['row']['key']==case.key and sha(text.encode())==q['prompt'] and rgb==first['rgb']
             and word in MENU[0] and choices.setdefault(key,word)==word,'not the registered pickup')
    need(len(choices)==10,'missing initial conditions')
    return choices


def play(bank,split,pickups,ask):
    """Return routing commitments only. Caller decides when to join physical outcomes."""
    answered,rows = {},[]
    for case in cases(split):
        key,_,_ = bank.question(case,[])
        item = pickups[key]
        need(item in MENU[0],'only admitted pickup histories')
        for mode in MODES:
            history = [item]
            refs = []
            def turn(resolved):
                stage,k,text,rgb = message(bank,case,history,mode=='clear',resolved)
                if k not in answered:
                    word = ask(stage,k,text,rgb)
                    need(word in (*MENU[stage],'INVALID'),'unknown action')
                    answered[k] = word
                refs.append(k)
                return answered[k]
            first = None if mode=='supplied' else turn(False)
            resolved = mode=='supplied' or first=='ASK'
            history.append(turn(True) if resolved else first)
            while len(history)<4 and history[-1]!='INVALID':
                history.append(turn(resolved))
            rows.append(dict(case=case.key,mode=mode,pickup=key,first=first,history=history,refs=refs))
    return rows,answered


def validate(rows,split):
    need(len(rows)==len(cases(split))*3,'incomplete aligned paths')
    for i in range(0,len(rows),12):
        for j in (0,3,6,9):
            clear,hidden,shown = rows[i+j:i+j+3]
            need([x['mode'] for x in (clear,hidden,shown)]==list(MODES) and
                 len({x['case'] for x in (clear,hidden,shown)})==1,'misaligned request')
            if hidden['first']=='ASK':
                need(hidden['history']==shown['history'] and hidden['refs'][1:]==shown['refs'],
                     'changed clarification path')
        for m in range(3):
            for j in (0,6):
                a,b = rows[i+j+m],rows[i+j+m+3]
                n = 2 if a['first']=='ASK' else 1
                need(a['first']==b['first'] and a['refs'][:n]==b['refs'][:n] and
                     a['history'][:2]==b['history'][:2],'future fault leaked')
        for j in (1,4):
            a,b = rows[i+j],rows[i+j+6]
            need(a['refs'][0]==b['refs'][0] and a['first']==b['first'],'private destination leaked')
            if a['first']!='ASK':
                need(a['history']==b['history'] and a['refs']==b['refs'],'intent leaked after guess')
    return rows
