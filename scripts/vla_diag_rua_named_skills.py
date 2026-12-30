"""Named skills on two real control returns. No policy, simulator or answer bank required."""
import base64
from hashlib import sha256
import json
import re

if __package__:
    from . import vla_diag_rua_jsonl as wire
else:
    import vla_diag_rua_jsonl as wire

need = wire.need
SIZE = 256*256*3
SCHEMA = 'named-skills-two-return-v1'
FIELDS = ('retry_first', 'second_to_basket')
ACTIONS = (('wait', 'retry'), ('tray', 'basket'))
PREFIX = 'Skill:'
HEADER = 'You operate a robot. Current images: front, then wrist.'
TASKS = (
    'The robot has attempted the first delivery. Compare its current placement to the request.\n'
    'wait: leave the first object where it is if correctly delivered.\n'
    'retry: try moving the first object to the other container if incorrectly delivered.',
    'Now choose a skill to deliver the second object named in the request.\n'
    'tray: place the second object in the wooden tray.\n'
    'basket: place the second object in the basket.')


def sha(raw):
    return sha256(raw).hexdigest()


def pin(obj):
    return sha(wire.encode(obj))


def prompt(user, field):
    need(field in FIELDS and type(user) is str and re.fullmatch('put the [a-z0-9 -]{1,212}',user),
         'unknown instruction or stage')
    return '\n'.join((HEADER, 'Request: '+user+'.', TASKS[FIELDS.index(field)],
                      'Complete "Skill:" with exactly one skill name.'))


def stage(text):
    need(type(text) is str and text.startswith(HEADER+'\nRequest: '), 'missing user request')
    line = text.split('\n')[1]
    user = line[len('Request: '):-1]
    hits = [j for j,f in enumerate(FIELDS) if text == prompt(user,f)]
    need(len(hits)==1, 'unrecognized skill menu')
    return hits[0]


def key(text, hashes):
    need(type(text) is str and len(hashes)==2 and all(re.fullmatch('[0-9a-f]{64}',d) for d in hashes),
         'invalid input commitments')
    return sha(bytes.fromhex(sha(text.encode())+''.join(hashes)))


def unpack(line):
    need(type(line) is bytes and len(line)<=530000 and line.endswith(b'\n'), 'invalid packet')
    msg = json.loads(line,object_pairs_hook=wire.strict_object)
    need(type(msg) is dict and set(msg)=={'text','rgb'} and type(msg['text']) is str and
         type(msg['rgb']) is str and wire.encode(msg)+b'\n'==line,'only text and two views permitted')
    rgb = base64.b64decode(msg['rgb'],validate=True)
    need(len(rgb)==2*SIZE, 'expected 256x256 RGB pair')
    return msg['text'],rgb,[sha(rgb[:SIZE]),sha(rgb[SIZE:])]


def translate(index, action):
    need(type(index) is int and index in (0,1) and type(action) is str and action in (*ACTIONS[index],'INVALID'),
         'wrong action for this return')
    return 'INVALID' if action=='INVALID' else ('false','true')[ACTIONS[index].index(action)]


def bridge(packet, ask):
    """One live binary-host request in, one named call out. Never sees a goal predicate."""
    if __package__:
        from . import vla_diag_rua_live_split as host
    else:
        import vla_diag_rua_live_split as host
    text,rgb,hashes = unpack(packet)
    parts = text.split('\n')
    need(len(parts)==4 and parts[1].startswith('User: ') and hashes[0]!=hashes[1], 'bad host packet')
    user = parts[1][len('User: '):-1]
    hits = [j for j,f in enumerate(FIELDS) if text==host.prompt(user,f)]
    need(len(hits)==1,'unknown host menu')
    j = hits[0]
    question = prompt(user,FIELDS[j])
    outgoing = wire.payload(question,rgb)
    target = key(question,hashes)
    line = ask(outgoing)
    action = wire.parse_reply(line,target)
    need(line==wire.encode(dict(question=target,answer=action))+b'\n','noncanonical skill')
    reply = wire.encode(dict(question=key(text,hashes),answer=translate(j,action)))+b'\n'
    return reply, dict(question=target,packet=sha(outgoing[:-1]),action=action,host=key(text,hashes),
                       original=sha(packet[:-1]),reply=sha(reply),field=FIELDS[j])


def handbacks(rows):
    """Only for validated, replayed sessions. A missing due return is not an abstention."""
    need(type(rows) is list and rows, 'empty ledger')
    seen, tokens = set(), set()
    stops = [0,0]
    delivered = [0,0,0]
    for row in rows:
        doc = row['receipt']
        session = doc['session']
        need(session not in seen,'repeated session')
        seen.add(session)
        expected = 1
        for j,d in enumerate(doc['decisions']):
            need(j<2 and j+1==expected and d['field']==FIELDS[j] and d['value'] in ('false','true','INVALID'),
                 'unknown, skipped or post-stop decision')
            if d['value']=='INVALID':
                stops[j]+=1
            else:
                expected+=1
        need(len(doc['decisions'])==min(2,expected) and len(doc['returns'])==expected and
             row['replay']['ticks']==280*expected,'missing or excess grant/return')
        for j,r in enumerate(doc['returns']):
            end = r['end']
            need(r['grant'] not in tokens and end['owner']=='supervisor' and end['session']==session and
                 r['confirmed']==280 and end['tick']==280*(j+1) and end['sim_us']==(j+1)*14_000_000,
                 'late, duplicated or foreign return')
            tokens.add(r['grant'])
            delivered[j]+=1
    n = len(rows)
    due = 3*n-2*stops[0]-stops[1]
    need(sum(delivered)==due,'unaccounted grant')
    return dict(positions=n,maximum_blocks=3*n,first_invalid=stops[0],second_invalid=stops[1],
                unissued_after_invalid=3*n-due,issued=due,returned_on_tick=sum(delivered),by_boundary=delivered,
                complete_paths=delivered[-1])
