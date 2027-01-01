"""Recount a completed OFT pair against the frozen Atlas kit. No worker or simulator."""
import json
from math import fsum
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import host459 as host
from host459 import N,H,PLAN,pin,np,require,panel

PAIR = 'de14f4c7e2f9230a0f5a5c5ed2d9ee1ef65207224911a6a4900295857dbda03a'


def check(kit,doc):
    plan,roster = host.roster(kit)
    require(doc['protocol']=='native-oft-first-pair-v1' and doc['plan']==PLAN and doc['claims']==148,
            'different trial scope')
    receipts = [x['receipt'] for x in doc['rows']]
    require(len(receipts)==len(roster)==2 and doc['pair']==pin(receipts) and
            len({x['first_nonlanguage'] for x in doc['rows']})==1, 'unpaired handoff')
    out = []
    for item,(ticket,record,trial) in zip(doc['rows'],roster,strict=True):
        row = item['receipt']
        full = panel.receipts.check(record,row,ticket,H)
        result = row['result']
        proc = result['physical']['process']
        online = result['online']
        clock = item['clock']
        first = proc['terminal']['strict_first']
        times = host.clock_report(clock,N,first)
        require(pin(full)==pin(times['full']) and pin(times)==pin(online['clock']) and item['replayed_separately'] is True and
                panel.digest(item['first_nonlanguage']),'changed timing or missing witness')
        leader = clock['wall_ns']
        require(clock['requests_ns']==clock['blocked_ns'] and len(clock['requests_ns'])==N//H and
                all(leader[i*H]<=lo<hi<=leader[i*H+1] for i,(lo,hi) in enumerate(clock['requests_ns'])),
                'wrong physical step')
        ms,ns = item['worker_ms'],item['exchange_ns']
        require(len(ms)==len(ns)==70 and all(type(k) is int and k>0 for k in [*ns,item['reset_exchange_ns']]) and
                all(type(k) in (float,int) and 0<k<120000 for k in ms) and
                pin(np.percentile(ms,[50,95]).tolist())==pin(online['worker_ms_p50_p95']),'missing latency')
        term = proc['terminal']
        out.append(dict(slot=ticket['slot'],direction=trial.goal,strict=term['strict'],relaxed=term['relaxed'],
                        first_strict=first,followed=term['followed'],strict20=term['strict20'],quality=proc['quality'],
                        stable_grips={k:len(v) for k,v in proc['stable_grips'].items()},close_segments=len(proc['close_segments']),
                        collateral_ticks=proc['collateral']['contact_ticks'],clock=times['full'],
                        worker_s=fsum(ms)/1000,relay_exchange_s=sum(ns)/1e9,reset_exchange_s=item['reset_exchange_ns']/1e9))
    require(pin(doc)==PAIR,'published first pair commitment changed')
    return dict(plan=PLAN,verified_requests=2,common_panel=len(plan['jobs']),pilot=len(plan['pilot_slots']),
                starts=1,world_resets=2,model_resets=2,predictions=140,score=None,pace=None,examples=out)


def run(kit):
    return check(kit,panel.load((HERE/'pair.json').read_bytes()))


if __name__=='__main__':
    with TemporaryDirectory() as folder:
        if len(sys.argv)==1:
            kit = Path(folder).resolve()/'full'
            panel.entry.kit.export(kit,'full')
        else:
            arg, = sys.argv[1:]
            kit = Path(arg).resolve(strict=True)
        print(json.dumps(run(kit),sort_keys=True,allow_nan=False))
