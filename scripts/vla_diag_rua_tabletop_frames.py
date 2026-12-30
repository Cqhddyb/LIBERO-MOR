"""Verify paired, non-advancing RGB reads on three post-step ticks of the same hand-back.

Public receipts contain only checksums and integer counts. No camera, policy or simulator is
needed to check the denominators. The host also checks both full state histories and pixels.
"""
from vla_diag_rua_handback_frames import digest, need, pin
from vla_diag_rua_tabletop_handback import TIMES, GOALS, inspect

PROTOCOL = 'atlas-tabletop-handoff-rgb-v1'
INDEX = '7dc40c6ecfe02f48f9c25b59c8bf80cb995fbeb066e099c66c63057bbb4d9f6a'
REPLAYS = '02191cc9a5e88f3951c8234cedbe89368f21727cd3638c2949667fc29562f23b'
PLAN = '3604bb6ae9c1124549ecc1cb07d41324017d12d3458f496c7764d286fc285c0c'
CAMERAS = ('agentview','robot0_eye_in_hand')
SIDE = 256
N = SIDE**2


def orders(index,plan,history):
    need(pin(index)==INDEX and pin(plan)==PLAN and pin(history)==REPLAYS and TIMES==(220,260,280),
         'different screening, controller, evidence or time base')
    out = []
    for i,ref in enumerate(index['admitted']):
        j = ref['source']
        job,h = plan['jobs'][j],history[j]
        d = h['physical']
        need(h['ticket']==dict(index=j,key=job['key'],roster=PLAN) and ref['replay']==pin(d)==h['replay'] and
             ref['request']==job['request'] and ref['slot']==job['slot'] and job['goal']==ref['branch']==GOALS[i%2]
             and ref['windows']==inspect(job['goal'],d['streams'])['windows'] and d['sim_us']==28_000_000,
             'different branch history')
        out.append(dict(source=j,slot=job['slot'],key=job['key'],states=d['states'],commands=d['commands'],
                        replay=h['replay'],locations=[ref['windows'][str(t)]['location'] for t in TIMES],
                        token=pin([PROTOCOL,CAMERAS,SIDE,TIMES,ref])))
    need(len(out)==len({r['token'] for r in out})==328 and [r['source'] for r in out[:8]]==list(range(8)),
         'incomplete roster')
    return out


def sample_key(ticket,tick):
    need(type(tick) is int and tick in TIMES,'unregistered tick')
    return pin([ticket['token'],tick])


def check_history(ticket,history):
    need(type(history) is list and len(history)==560 and all(map(digest,history)) and pin(history)==ticket['states'],
         'state history changed')
    return [history[t-1] for t in TIMES]


def check_delta(data,same):
    need(set(data)=={'changed','abs_sum'} and all(type(x) is int for x in data.values()),'pixel count types')
    n,s = data['changed'],data['abs_sum']
    need(0<=n<=N and n<=s<=765*n and (n==0)==same,'impossible RGB difference')


def verify(ticket,row,history=None):
    need(set(row)=={'token','reconstructed','replayed','commands','prefix','states','views','delta'} and
         row['token']==ticket['token'] and row['reconstructed']==row['replayed']==ticket['replay'] and
         digest(row['prefix']) and row['commands']==ticket['commands'] and row['states']==ticket['states'],
         'action or replay mismatch')
    traces = check_history(ticket,history) if history is not None else None
    for j,(t,v) in enumerate(zip(TIMES,row['views'],strict=True)):
        need(set(v)=={'tick','capture','before','after_first','after_second','rgb','repeat'} and
             type(v['tick']) is int and v['tick']==t and v['capture']==sample_key(ticket,t),'wrong time or owner')
        need(digest(v['before']) and v['before']==v['after_first']==v['after_second'] and
             (traces is None or traces[j]==v['before']),'observation moved or misaligned state')
        need(type(v['rgb']) is list and len(v['rgb'])==2 and all(map(digest,v['rgb'])) and
             v['rgb'][0]!=v['rgb'][1] and v['rgb']==v['repeat'],'non-repeatable or invalid cameras')
    current = row['views'][-1]['rgb']
    for diffs,v in zip(row['delta'],row['views'][:-1],strict=True):
        for d,a,b in zip(diffs,v['rgb'],current,strict=True):
            check_delta(d,a==b)


def compare(pairs):
    return dict(n=len(pairs),same_front=sum(a[0]==b[0] for a,b in pairs),
                same_wrist=sum(a[1]==b[1] for a,b in pairs),same_both=sum(a==b for a,b in pairs))


def report(tickets,rows):
    need(rows and len(rows)%2==0 and len({t['token'] for t in tickets})==len(rows),'incomplete branch pairs')
    for t,r in zip(tickets,rows,strict=True):
        verify(t,r)
    slots = [a['slot'] for a in tickets[::2]]
    need(slots==sorted(set(slots)) and all(a['slot']==b['slot'] and a['source']%2==0 and b['source']==a['source']+1
         for a,b in zip(tickets[::2],tickets[1::2],strict=True)),'different resets or directions')
    by_tick,stale = {},{}
    for j,tick in enumerate(TIMES):
        rgb = [r['views'][j]['rgb'] for r in rows]
        by_tick[str(tick)] = compare(list(zip(rgb[::2],rgb[1::2],strict=True)))
        if tick==280:
            continue
        def cohort(indices):
            base = compare([(rgb[i],rows[i]['views'][-1]['rgb']) for i in indices])
            for c,camera in enumerate(CAMERAS):
                delta = [rows[i]['delta'][j][c] for i in indices]
                base[camera] = dict(pixels=N*len(delta),changed=sum(d['changed'] for d in delta),
                                    abs_sum=sum(d['abs_sum'] for d in delta))
            return base
        same = [t['locations'][j]==t['locations'][-1] for t in tickets]
        stale[str(tick)] = dict(age_ms=50*(280-tick),all=cohort(range(len(rows))),
                               same_label=cohort([i for i,x in enumerate(same) if x]),
                               changed_label=cohort([i for i,x in enumerate(same) if not x]))
    return dict(protocol=PROTOCOL,receipts=pin(rows),branches=len(rows),resets=len(slots),
                verified_ticks_per_pass=560*len(rows),repeated_dual_reads=3*len(rows),
                opposite_directions=by_tick,versus_handback=stale,model_calls=0,online_latency=None,score=None)
