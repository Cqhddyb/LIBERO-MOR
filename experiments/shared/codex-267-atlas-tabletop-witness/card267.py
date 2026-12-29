"""Recount the privileged geometry controls. Camera admission and policy scores are NOT inferred."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import run267 as run
from run267 import encode, need, read, save, sha

PILOT = '3b4abf816b21229c67e6df62bb874a1d87f491ce33c2a86dbfef9f5fa06b8eb7'
REST = '4caea2abcb7372af36a0b0802e966a7c05d9a788f65199d9748e969b91d5bb07'


def totals(jobs,flags,indices):
    rows = [flags[i] for i in indices]
    need(all((v['strict20'] is not None)==v['followed'] and
             (v['lost'] is not None)==(v['first_strict'] is not None) for v in rows),'follow-up mismatch')
    return dict(n=len(rows),semantics=len({jobs[i]['semantic'] for i in indices}),
                witnessed_semantics=len({jobs[i]['semantic'] for i in indices if flags[i]['witnessed']}),
                ever_strict=sum(v['first_strict'] is not None for v in rows),
                **{k:sum(v[k] is True for v in rows) for k in rows[0] if k!='first_strict'})


def summarize(jobs,flags):
    need(len(jobs)==len(flags)==350,'partial control panel')
    slots = []
    rooms = {name:Counter(n=0,witnessed=0,both=0,one=0,neither=0) for name in run.p.SURFACES}
    meanings = defaultdict(set)
    for i in range(0,len(jobs),2):
        a,b = jobs[i:i+2]
        need(a['slot']==b['slot'] and a['reset']==b['reset'] and (a['goal'],b['goal'])==run.p.GOALS,'unpaired')
        room = run.cpu.scene(a['slot']).arena
        passes = int(flags[i]['witnessed'])+int(flags[i+1]['witnessed'])
        rooms[room].update(n=2,witnessed=passes)
        rooms[room][('neither','one','both')[passes]] += 1
        if passes==2:
            slots.append(a['slot'])
            for j in (a,b):
                meanings[j['semantic']].add(room)
    history = run.p.locked()[0]['prior_surfaces']
    hist = {str(n):[0]*5 for n in range(3)}
    for m,n in history.items():
        hist[str(n)][len(meanings.get(m,()))] += 1
    need(sum(map(len,meanings.values()))==2*len(slots) and sum(hist['1'])==58,'semantic accounting')
    return dict(all=totals(jobs,flags,range(350)),outside_pilot=totals(jobs,flags,range(8,350)),
                directions={k:totals(jobs,flags,range(i,350,2)) for i,k in enumerate(run.p.GOALS)},
                balanced_semantics=len(meanings),balanced_requests=2*len(slots),witnessed_slots=slots,
                by_surface={k:dict(v) for k,v in rooms.items()},by_previous_surfaces=hist,
                unconfirmed=[i for i,v in enumerate(flags) if not v['witnessed']])


def aggregate(rows):
    jobs,pin = run.plan.locked()
    need(type(rows) is list and len(rows) in (8,350) and sha(encode(rows[:8]))==PILOT,'pilot or size mismatch')
    need(len(rows)==8 or sha(encode(rows[8:]))==REST,'unverified remainder')
    flags = [run.inspect(i,t) for i,t in enumerate(rows)]
    need(len({v['physical']['states'] for v in rows})==len(rows),'duplicated state trace')
    return dict(schema='atlas-tabletop-motion-v1',plan=pin,pilot=PILOT,registered=len(jobs),controls=len(rows),
                ticks=560*len(rows),cpu_replay_ticks=560*len(rows),receipts=sha(encode(rows)),verdicts=sha(encode(flags)),
                new_policy_trials=0,new_graphs=0,camera_intersection=None,
                summary=summarize(jobs,flags) if len(rows)==350 else None)


def check(write=False):
    rows = read(HERE/'pilot.json')
    need(len(rows)==8,'pilot replaced')
    f = HERE/'rest.json.gz'
    if REST is not None:
        raw = gzip.decompress(f.read_bytes())
        tail = json.loads(raw)
        need(type(tail) is list and len(tail)==342 and raw==encode(tail)+b'\n','bad supplement')
        rows += tail
    else:
        need(not f.exists(),'unregistered raw receipts')
    card = aggregate(rows)
    path = HERE/'card.json'
    if card['summary'] is None:
        need(not write and not path.exists(),'no early card')
    else:
        if write:
            save(path,card)
        need(encode(card)==encode(read(path)),'summary drift')
    return card


if __name__=='__main__':
    need(sys.argv[1:] in ([],['--write']),'only --write supported')
    result = check(len(sys.argv)>1)
    print(sha(encode(result)))
    print(json.dumps(result,sort_keys=True))
