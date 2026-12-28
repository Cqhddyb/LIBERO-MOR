"""Order-free policy metrics for two targets going to a single receiver.

Use only on the evaluator side. A confirmed local placement is not a joint success.
"""
from math import isclose, isfinite

if __package__:
    from . import vla_diag_atlas_pack_score as judge
else:
    import vla_diag_atlas_pack_score as judge

metrics,pack,need = judge.metrics,judge.pack,judge.need
N = judge.HORIZON


def local(codes, fingers):
    """First completed 10-tick window, then gaps on this object only. All ticks are one-based."""
    settled = ''.join('1' if c=='3' and f=='0' else '0' for c,f in zip(codes,fingers,strict=True))
    j = settled.find('1'*10)
    end = settled.endswith('1'*10)
    if j<0:
        return dict(first=None,end=end,after=None)
    first = j+10
    missing = [t for t in range(first,N) if settled[t]=='0']
    pred = any(codes[t] in '02' for t in missing)
    contact = any(codes[t] in '01' for t in missing)
    finger = any(fingers[t]!='0' for t in missing)
    return dict(first=first,end=end,after=dict(observed=N-first,gap_ticks=len(missing),
        first_gap=missing[0]+1 if missing else None,predicate=pred,direct_contact=contact,finger=finger,
        only_contact=contact and not pred and not finger))


def score(scene_id, streams, close_segments):
    """Score the two placements symmetrically. Do not use the witness controller's A-then-B order."""
    basic = judge.score(scene_id,streams)
    need(type(close_segments) is list and all(type(x) is int and 3<=x<=N for x in close_segments) and
         all(b-a>=6 for a,b in zip(close_segments,close_segments[1:])), 'invalid close confirmations')
    a,b,_,receiver,_ = map(pack.bank.inst,pack.scene(scene_id).objects)
    atoms,fingers = streams['atoms'],streams['fingers']
    masks = [{k:int(v[t]) for k,v in fingers.items() if v[t]!='0'} for t in range(N)]
    joint = [x in '13' and y in '13' for x,y in zip(atoms['ar'],atoms['br'],strict=True)]
    terminal = metrics.score_episode_events(joint,masks,primary_targets=[a,b],allowed_receivers=[receiver])
    need(all(terminal[k]==basic[k] for k in ('strict','other_run3','strict20','followed')),'joint judge drift')
    targets = {'ar':a,'br':b}
    placed = {k:local(atoms[k],fingers[obj]) for k,obj in targets.items()}
    ticks = [v['first'] for v in placed.values() if v['first'] is not None]
    first = [k for k,v in placed.items() if ticks and v['first']==min(ticks)]
    leader = 'tie' if len(first)==2 else first[0] if first else None
    grips = {k:metrics._episodes(1 if f=='3' else -1 for f in fingers[obj]) for k,obj in targets.items()}
    brush = streams['collateral']['minimal_effect'] and streams['collateral']['contact_ticks']>0
    first_pass = (basic['tolerant'] and basic['strict'] and not brush and len(close_segments)==2 and
                  all(len(v)==1 for v in grips.values()))
    return dict(terminal=terminal,tolerant=basic['tolerant'],first_pass=first_pass,grips=grips,
                extra_close=len(close_segments)>2,regrasp=any(len(v)>1 for v in grips.values()),
                light_contact=brush,wrong_plate=basic['wrong_plate'],placed=placed,leader=leader,
                supported_released=basic['both_supported_released'])


def validate_online(online, chunk, first):
    """Synchronous lockstep only. Frame, clock and query counts must describe the same episode."""
    need(type(chunk) is int and 1<=chunk<=N and
         set(online)=={'clock','query_ticks','worker_ms_p50_p95'} and
         online['query_ticks']==list(range(1,N+1,chunk)) and set(online['clock'])=={'full','first_strict'},
         'missing or changed replan schedule')
    a,b = online['worker_ms_p50_p95']
    need(type(a) is type(b) is float and 0<a<=b and isfinite(b),'missing worker timing')
    for section,ticks in (('full',N),('first_strict',first)):
        c = online['clock'][section]
        if ticks is None:
            need(c is None,'time reported for a missing event')
            continue
        need(type(c) is dict and set(c)=={'ticks','sim_s','wall_s','wall_minus_sim_s','sim_per_wall','blocked_s',
             'request_union_s','request_sum_s','complete_calls','inflight_calls','nonblocking_inflight_s','p50_ms','p95_ms'}
             and all(type(v) in (int,float) and isfinite(v) for v in c.values()),'invalid clock fields')
        wall,sim = c['wall_s'],c['sim_s']
        need(c['ticks']==ticks and abs(sim-ticks/20)<1e-7 and
             c['complete_calls']==(ticks+chunk-1)//chunk and c['inflight_calls']==c['nonblocking_inflight_s']==0 and
             0<c['blocked_s']==c['request_sum_s']==c['request_union_s']<wall and 0<c['p50_ms']<=c['p95_ms'] and
             isclose(c['wall_minus_sim_s'],wall-sim,abs_tol=1e-9) and isclose(c['sim_per_wall'],sim/wall),
             'inconsistent clock or uncharged inference')
    if first is not None:
        early,full = online['clock']['first_strict'],online['clock']['full']
        need(early['wall_s']<=full['wall_s'] and early['blocked_s']<=full['blocked_s'] and
             (early==full if first==N else early['wall_s']<full['wall_s']),'invalid prefix timer')
