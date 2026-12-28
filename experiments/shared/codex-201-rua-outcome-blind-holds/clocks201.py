"""Attribute HOLD replay costs to a renderer, never to the policy that generated the prefix."""
from math import isclose, isfinite

import handoff201 as handoff
import interruption201 as stop
from handoff201 import HERE, encode, need, p, read, sha
from card197 import clock_totals


ORIGIN_RETURN = 'screened_origin_return'


def readback(s, rows, *, source, destination, assigned, completed, receiver=None):
    """Call at collection with both read-back grants, not just the planned contract."""
    grant = handoff.contract(s)
    need(encode(source)==encode(destination)==encode(grant),'inconsistent grant copies')
    need(encode(assigned)==encode(dict(roster=handoff.run.PLAN,slots=p.slots(s))) and
         encode([r['ticket'] for r in rows])==encode(grant['tickets']) and completed==sha(encode(rows)),
         'changed assignment, receipt order or completion')
    need(receiver==(ORIGIN_RETURN if s==8 else None),'unregistered receiver')
    result = dict(schema='hold-route-readback-v1',shard=s,transfer=grant['transfer'],screen=handoff.GATE,
                  source=sha(encode(source)),destination=sha(encode(destination)),assigned=assigned,complete=completed)
    if s==8:
        # The grant and receiver occupy separate directories on one host, not two independent hosts.
        result.update(schema='hold-route-readback-v2',receiver=receiver)
    return result


def check_routes(parts, bindings, receipts):
    """The expected allocation is not evidence that any particular shard finished."""
    prior = read(HERE/'handoff.json')
    need(encode(handoff.roster())==encode(prior) and sha(encode(prior))==handoff.contract(6)['transfer'],
         'unrecognized transfer')
    seen = [s for s in handoff.PARTS if s in parts]
    completed = set(seen)-{7}
    need(tuple(seen)==handoff.PARTS[:len(seen)] and set(receipts)==completed,'missing or unpaired transfer')
    transferred = {str(s) for s in completed}
    if 7 in seen:
        stop.verify(parts[7])
        need(bindings.get('interrupted7')==stop.PREFIX,'missing prefix binding')
        transferred.add('interrupted7')
    prev = {k:v for k,v in bindings.items() if k not in transferred}
    need(all(prior['prior'].get(k)==v for k,v in prev.items()) and (not seen or prev==prior['prior']),
         'original evidence changed or incomplete before transfer')
    accepted = {}
    for s in sorted(completed):
        r = receipts[s]
        grant = handoff.contract(s)
        expected = readback(s,parts[s],source=grant,destination=grant,assigned=r['assigned'],
                            completed=bindings[str(s)],receiver=r.get('receiver'))
        need(encode(r)==encode(expected),'unverified transfer readback')
        accepted[str(s)] = sha(encode(r))
    result = dict(transfer=sha(encode(prior)),screen=handoff.GATE,readbacks=accepted)
    if 7 in seen:
        result['interrupted7'] = stop.PIN
    if '8' in accepted:
        result['receiver8'] = ORIGIN_RETURN
    return result


def receipts():
    files = list(HERE.glob('readback*.json'))
    docs = {s:read(HERE/f'readback{s}.json') for s in handoff.PARTS if (HERE/f'readback{s}.json').is_file()}
    need(len(files)==len(docs),'unknown route file')
    return docs


def sample(c):
    for key in ('wall_s','sim_s','sim_per_wall','wall_minus_sim_s','ticks','complete_calls','inflight_calls',
                'request_sum_s','request_union_s','blocked_s','nonblocking_inflight_s'):
        need(type(c.get(key)) in (int,float) and isfinite(c[key]),'invalid timer')
    wall,sim = c['wall_s'],c['sim_s']
    need(c['ticks']==560 and abs(sim-28)<1e-7 and wall>0 and
         isclose(c['sim_per_wall'],sim/wall,rel_tol=1e-10) and
         isclose(c['wall_minus_sim_s'],wall-sim,abs_tol=1e-9) and
         c['complete_calls']==c['inflight_calls']==c['blocked_s']==c['nonblocking_inflight_s']==
         c['request_sum_s']==c['request_union_s']==0 and c['p50_ms'] is c['p95_ms'] is None,
         'inconsistent HOLD timer or charged model request')
    return c


def split(docs, usable, proof):
    transferred = {i for s in handoff.PARTS if str(s) in proof['readbacks'] for i in p.slots(s)}
    need('7' not in proof['readbacks'],'no full readback for the interrupted transfer')
    if 'interrupted7' in proof:
        need(proof['interrupted7']==stop.PIN and '6' in proof['readbacks'],'unbound interrupted transfer')
        transferred.update(set(p.slots(7))-set(stop.EXCLUDED))
    returned = '8' in proof['readbacks']
    need((proof.get('receiver8')==ORIGIN_RETURN and 'interrupted7' in proof) if returned else
         'receiver8' not in proof,'missing or spurious origin receiver')
    home = set(p.slots(8)) if returned else set()
    groups = {'original':[], 'screened_secondary':[], ORIGIN_RETURN:[]}
    for i in sorted(usable):
        if usable[i]['status']!='new_hold':
            continue
        routed = any(i in p.slots(s) for s in handoff.PARTS)
        need((i in transferred)==routed and docs[i]['ticket']==p.ticket(i) and docs[i]['ticket']['mode']=='hold','unexpected clock source')
        bucket = ORIGIN_RETURN if i in home else 'screened_secondary' if routed else 'original'
        groups[bucket].append(sample(docs[i]['clock']['full']))
    return {k:clock_totals(v) for k,v in groups.items() if v}
