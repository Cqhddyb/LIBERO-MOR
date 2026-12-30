"""Offline reader. Check timed views against both recorded command and state digests."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-288-rua-handback-window'))
from audit288 import a,read,pin,require,dump,compare
import vla_diag_rua_handback_frames as frame

PILOT = '66d7dc6528836480dca93465c321a24fec6a091204b78fc3927e7a2b81148792'
PLAN = 'eb9944783f3e00b2b33b89576c7224098c5c15a3d2b162550d9b666473c0ec6b'


@lru_cache(None)
def evidence():
    prefix = read(HERE.parent/'codex-288-rua-handback-window'/'prefixes.json.gz')
    require(compare(prefix)['prefixes']==frame.PREFIXES,'changed prefix bank')
    tickets = frame.orders(prefix)
    require(pin(tickets)==PLAN,'changed collection plan')
    raw = a.old.load(a.HERE/'pilot.json.gz',a.PILOT)+a.old.load(a.HERE/'rest.json.gz',a.REST)
    _,refs = a.swap.recount()
    return tickets,raw,refs


def panel(phase):
    require(phase in ('dev','transfer'),'unknown split')
    dev = phase=='dev'
    tickets,raw,refs = evidence()
    tickets = tickets[:8] if dev else tickets[8:]
    rows = read(HERE/('pilot.json.gz' if dev else 'rest.json.gz'))
    require(not dev or pin(rows)==PILOT,'different pilot')
    items = []
    states = []
    for ticket,row in zip(tickets,rows,strict=True):
        i = ticket['source']['index']
        record = raw[i]
        ref = refs[i]
        require(ref['goal']==('ap-br','ar-bp')[i%4-1] and (ref['slot']<4)==dev and
                ticket['source']['receipt']==record['replay']==pin(record['physical']) and
                record['physical']['commands']==ticket['source']['commands'],'source mismatch')
        states.append(record['physical']['states'])
        items.append((ref,row,record['physical']['streams']))
    return frame.report(tickets,rows,states),items


def card():
    return dict(plan=PLAN,protocol=frame.SCHEMA,dev=panel('dev')[0],transfer=panel('transfer')[0],
                new_rollouts=0,model_calls=0)


if __name__=='__main__':
    require(len(sys.argv)==1,'offline verification only')
    doc = card()
    require(pin(doc)==pin(read(HERE/'card.json')),'different camera report')
    print(dump(doc).decode())
