"""One explicit, two-block recovery decision for a trusted lockstep simulator.

This module never consults the desired placement to dispatch a skill. The
independent host supplies physics samples, raw action bytes and an episode ID.
"""
from hashlib import sha256
import math
from pathlib import Path
import re
import struct
from time import perf_counter_ns as clock

if __package__:
    from . import vla_diag_rua_jsonl as wire, vla_diag_rua_split_card as judge
else:
    import vla_diag_rua_jsonl as wire, vla_diag_rua_split_card as judge

base = judge.base
need, pin, valid = base.need, base.pin, base.valid
LETTERS = 'ABCD'
SIZE = 256*256*3
BINS = {'p':'wooden tray','r':'basket'}
ROLES = ('first','second','tray','basket','bystander')
OPTIONS = ((False,'p'),(False,'r'),(True,'p'),(True,'r'))
MENUS = tuple(OPTIONS[i:]+OPTIONS[:i] for i in range(4))
IDLE = struct.pack('<7f',0,0,0,0,0,0,-1)
SCHEMA = 'explicit-split-return-v1'


def sha(raw):
    return sha256(raw).hexdigest()


def instruction(objects,goal):
    need(goal in base.GOALS and len(objects)==2 and objects[0]!=objects[1] and
         all(isinstance(x,str) and re.fullmatch('[a-z][a-z0-9 -]{0,59}',x) for x in objects),'bad request')
    return f'put the {objects[0]} in the {BINS[goal[1]]} and the {objects[1]} in the {BINS[goal[-1]]}'


def prompt(text,menu):
    need(type(menu) is int and menu in range(4) and isinstance(text,str) and text.startswith('put the ')
         and re.fullmatch('[a-z0-9 -]{1,220}',text),'invalid menu or text')
    names = {True:'Flip the first delivery',False:'Leave the first object alone'}
    options = [f'{letter}: {names[flip]}; send the second object to the {BINS[dest]}.'
               for letter,(flip,dest) in zip(LETTERS,MENUS[menu],strict=True)]
    return '\n'.join(['Choose a robot tool.',
        'Image 1 is the front view. Image 2 is the wrist view.',
        'The robot tried to deliver the FIRST named object. It may have gone to the wrong container.',
        'Leave it alone if correct. To fix a wrong delivery, FLIP attempts to move it to the other container',
        'relative to the first attempt. Either way, choose where to send the SECOND named object.',
        'User: '+text+'.',*options,'Reply only A, B, C or D.'])


def decode(letter,menu):
    need(type(menu) is int and menu in range(4) and letter in (*LETTERS,'INVALID'),'invalid decision')
    return None if letter=='INVALID' else MENUS[menu][LETTERS.index(letter)]


def route(initial,choice):
    """Initial *skill* and participant choice only; never pass the correct answer here."""
    need(initial in base.GOALS and choice in OPTIONS and type(choice[0]) is bool,'bad delegation')
    flip,dest = choice
    return base.ARMS[2*int(flip)+int(dest!=initial[-1])], (
        ('first',initial[-1]) if flip else ('wait',None),('second',dest))


def question(text,images):
    need(len(images)==2 and all(map(valid,images)),'bad camera commitments')
    return sha(bytes.fromhex(sha(text.encode())+''.join(images)))


def advance(chain,applied):
    need(valid(chain) and type(applied) is bytes and len(applied)==28 and
         all(math.isfinite(z) and abs(z)<=1 for z in struct.unpack('<7f',applied)),'invalid command')
    return sha(bytes.fromhex(chain)+applied)


def stamp(sim,session,tick,chain,owner):
    row = sim.stamp()
    need(isinstance(row,dict) and set(row)=={'session','tick','owner','state','chain','sim_us'} and
         row['session']==session and row['chain']==chain and row['owner']==owner and valid(row['state']) and
         type(row['tick']) is type(row['sim_us']) is int and row['tick']==tick and row['sim_us']==tick*50_000,
         'wrong session, time, owner or command chain')
    return row.copy()


def block(sim,folder,prior,index,operation):
    start = prior['tick']
    request = dict(begin=prior,end=start+280,operation=list(operation))
    token = pin(request)
    wire.save(folder/f'grant{index}.json',dict(request,token=token))
    history = []
    active = True
    def confirm(requested,applied):
        nonlocal active
        need(active,'previous confirmation failed or grant closed')
        active = False
        need(len(history)<280 and type(requested) is bytes and requested==applied and
             (operation[0]!='wait' or applied==IDLE),'overrun, lossy action or non-idle wait')
        chain = advance((history[-1] if history else prior)['chain'],applied)
        tick = start+len(history)+1
        owner = 'supervisor' if tick==start+280 else token
        history.append(stamp(sim,prior['session'],tick,chain,owner))
        active = True
    begin = clock()
    sim.execute(token,operation,confirm)
    elapsed = clock()-begin
    need(active and len(history)==280,'partial or corrupted grant')
    active = False
    end = history[-1]
    need(stamp(sim,prior['session'],start+280,end['chain'],'supervisor')==end,'moved after return')
    receipt = dict(grant=token,confirmed=len(history),history=pin(history),end=end,elapsed_ns=elapsed)
    wire.save(folder/f'return{index}.json',receipt)
    return receipt


def transport(evidence):
    """Do not take the skill's claim to have carried the target on trust."""
    events = []
    for i,(body,samples) in enumerate(zip(('first','first','second'),evidence['motion'],strict=True)):
        mask = evidence['streams']['fingers'][body][280*i:280*(i+1)]
        need(len(mask)==len(samples)==280,'incomplete movement samples')
        count = 0
        grip = lift = carry = None
        for j,(flag,(up,xy)) in enumerate(zip(mask,samples,strict=True),1):
            need(all(type(x) in (float,int) and math.isfinite(x) for x in (up,xy)) and xy>=0,
                 'invalid relative displacement')
            count = count+1 if flag=='3' else 0
            if count>=3:
                grip = grip or j
                if up>=.030:
                    lift = lift or j
                    if xy>=.100:
                        carry = carry or j
        events.append([grip,lift,carry])
    need(pin(events)==pin(evidence['events']),'claimed motion does not match tick evidence')


def handback(root,grant,sim,ask):
    """Use a stable private ledger directory. Any started session is spent, even on failure."""
    entered = clock()
    need(set(grant)=={'session','state','chain','prefix','profile','images','initial','menu','objects','goal',
                      'boundary_ns'} and type(grant['boundary_ns']) is int and 0<=grant['boundary_ns']<=entered and
         all(valid(grant[k]) for k in ('session','state','chain','prefix','profile')) and
         grant['initial'] in base.GOALS and type(grant['objects']) is list and type(grant['images']) is list,
         'invalid precommitment')
    session,chain = grant['session'],grant['chain']
    text = prompt(instruction(grant['objects'],grant['goal']),grant['menu'])
    key = question(text,grant['images'])
    locked = pin(grant)
    folder = Path(root)/session
    folder.mkdir()
    wire.save(folder/'started.json',dict(schema=SCHEMA,grant=locked))
    start = grant['boundary_ns']
    initial = stamp(sim,session,280,chain,'supervisor')
    need(initial['state']==grant['state'] and sim.prefix()==grant['prefix'] and
         pin(grant)==locked and stamp(sim,session,280,chain,'supervisor')==initial,'wrong hand-back')
    before = clock()
    front,wrist = sim.capture()
    camera = clock()-before
    need(all(type(x) is bytes and len(x)==SIZE for x in (front,wrist)) and
         [sha(front),sha(wrist)]==grant['images'] and front!=wrist and pin(grant)==locked and
         stamp(sim,session,280,chain,'supervisor')==initial,'changed images or capture advanced physics')
    line = wire.payload(text,front+wrist)
    wire.save(folder/'issued.json',dict(question=key,packet=sha(line[:-1])))
    before = clock()
    reply = ask(line)
    wait = clock()-before
    letter = wire.parse_reply(reply,key)
    need(pin(grant)==locked and stamp(sim,session,280,chain,'supervisor')==initial,'changed during decision')
    letter = letter if letter in tuple(LETTERS) else 'INVALID'
    choice = decode(letter,grant['menu'])
    decision = dict(question=key,letter=letter,wait_ns=wait,camera_ns=camera)
    wire.save(folder/'decision.json',decision)
    result = dict(schema=SCHEMA,grant=locked,decision=decision,arm=None,returns=[],outcome=None,
                  pre_entry_ns=entered-start,decision_ready_ns=clock()-start)
    if choice is not None:
        arm,operations = route(grant['initial'],choice)
        result['arm'] = arm
        last = initial
        for i,operation in enumerate(operations,1):
            receipt = block(sim,folder,last,i,operation)
            result['returns'].append(receipt)
            last = receipt['end']
        finished = clock()
        evidence = sim.evidence()
        need(set(evidence)=={'end','events','streams','modes','motion'} and evidence['end']==last and
             pin([base.segment(evidence['streams'],280),evidence['events'][0]])==grant['prefix'] and
             pin(grant)==locked and stamp(sim,session,840,last['chain'],'supervisor')==last,'unbound evidence')
        transport(evidence)
        result['outcome'] = judge.adjudicate(grant['goal'],ROLES,arm,evidence['streams'],
                                              evidence['events'],evidence['modes'])
        result['evidence'] = pin(evidence)
    else:
        finished = clock()
    result.update(total_ns=finished-start,judge_ns=clock()-finished if choice is not None else 0,
                  simulated_suffix_us=28_000_000 if choice is not None else 0)
    wire.save(folder/'sealed.json',result)
    return result
