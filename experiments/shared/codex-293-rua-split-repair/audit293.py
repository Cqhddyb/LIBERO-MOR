"""No simulator required: bind 285 action records, 288 prefixes, 289 hand-backs and 293 branches."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts')]
import vla_diag_rua_handback_frames as handback
import vla_diag_rua_split_card as card
from vla_diag_rua_split_repair import need,pin,orders,valid,verify,GOALS,VERSION

PLAN = 'b92c61ef2a1976fc96001f678653f2873973d2f25b1c9be90f79d0d22e365508'
PHASES = ('pilot','rest')
PARENTS = ('b0f8273581909ac1e6e0768c9232d7548701f9a587a27f2c34fb1d1871e93936',
           'ebaff283bc8282ae998aac69b39e19038566791f13cedcedf8b9fc0a27c33f51')
VIEWS = ('66d7dc6528836480dca93465c321a24fec6a091204b78fc3927e7a2b81148792',
         '76da1223a16df6704fdc5ccfed82bbee548abef66ec20f687c6d6ca2878d80ea')
PILOT = 'e85059830bc277602f773d459cfca5f0773b2a3d04431f9fdfa152dc3d2a420e'


def dump(d):
    return json.dumps(d,sort_keys=True,allow_nan=False,separators=(',',':')).encode()


def load(path,seal):
    raw = path.read_bytes()
    if path.suffix=='.gz':
        raw = gzip.decompress(raw)
    else:
        raw = raw.replace(b'\r\n',b'\n')
    obj = json.loads(raw)
    need(raw==dump(obj)+b'\n' and valid(seal) and pin(obj)==seal,'altered '+path.name)
    return obj


def admitted():
    doc = load(SHARED/'codex-282-rua-square-swap'/'card.json',
               '63d04db4caccdf356afa78cf982efd507dec7482b7dd67a6921d627003d4c79a')
    slots = doc['admitted']
    need(slots==sorted(set(slots)) and len(slots)==150 and slots[:4]==[0,1,2,3],'wrong source slots')
    return slots


@lru_cache(None)
def checked(phase,seal):
    need(phase in PHASES and (phase!='pilot' or seal==PILOT),'unknown split')
    k = PHASES.index(phase)
    name = phase+'.json.gz'
    raw = load(SHARED/'codex-285-rua-physical-tools'/name,PARENTS[k])
    tickets = handback.orders(load(SHARED/'codex-288-rua-handback-window'/'prefixes.json.gz',handback.PREFIXES))
    frames = load(SHARED/'codex-289-rua-handback-frames'/name,VIEWS[k])
    rows = load(HERE/name,seal)
    need(len(rows)==(32,1168)[k],'missing branches')
    slots = admitted()[4:] if k else range(4)
    for i,(source,view) in enumerate(zip(tickets[8:] if k else tickets[:8],frames,strict=True)):
        s = source['source']
        slot = slots[i//2]
        old = raw[s['index']-16*k]
        data = old['physical']
        need(s['index']==i//2*4+i%2+1+16*k and s['key']==old['ticket']['key'] and
             pin(data)==s['receipt']==old['replay'] and data['commands']==s['commands'],'different parent')
        handback.verify(source,view,data['states'])
        block = rows[4*i:4*i+4]
        scene = block[0]['ticket']['scene']
        jobs = orders(source,view['views'][1],slot,scene,data['reset'],GOALS[i%2])
        for t,row in zip(jobs,block,strict=True):
            verify(t,row,card.names(scene),data)
    return rows


def report(phase,seal):
    rows = checked(phase,seal)
    tab = card.grid(rows)
    from recount293 import independent
    independent(rows,tab)
    return card.report(rows,tab)


def full(transfer):
    rows = checked('pilot',PILOT)+checked('rest',transfer)
    need(pin([r['ticket'] for r in rows])==PLAN,'unregistered panel')
    return dict(version=VERSION,plan=PLAN,model_calls=0,hz=20,horizon=840,
                dev=report('pilot',PILOT),transfer=report('rest',transfer))


if __name__=='__main__':
    need(sys.argv[1:] in (['pilot'],['verify']),'use pilot or verify')
    if sys.argv[1]=='pilot':
        print(dump(report('pilot',PILOT)).decode())
    else:
        from seal293 import REST,CARD
        doc = full(REST)
        need(pin(doc)==pin(load(HERE/'card.json',CARD)),'different card')
        print(dump(doc).decode())
