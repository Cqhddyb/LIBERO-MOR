"""Offline recount for complete synchronized four-instruction Lift & Return groups.

No worker, renderer, or replay is started. A seal is an integrity check, not independent
attestation of how the original processes ran. Check the private archive separately.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_matched as match
import vla_diag_rua_lift as lift
from vla_diag_rua_matched import N, H, ARMS, VIEWS, LIMIT_NS, valid, require, pin, encode


def design(start, brain, motor, reports):
    """start must come from lift.catalog() independently of the submitting party."""
    require(start['ticks']==N and start['wall_limit_ns']==LIMIT_NS and
            lift.view.project(start['screen'])['screen']==pin(start['screen']), 'wrong physical profile')
    regs = []
    for i in range(4):
        meta,_ = lift.task.generate(start['index'],i)
        require(meta['request']==start['requests'][i] and meta['bddl']==start['bddl'][i] and
                meta['seed']==start['seed'], 'wrong task binding')
        regs.append(match.register(meta['request'],pin(start['screen']),meta['instruction'],brain,motor,
                                   reports=reports))
    return dict(schema='lift-synchronized-osc-v1', start=pin(start), quartet=start['id'], jobs=regs)


def job(start,role,reg,arm):
    return dict(quartet=start['id'],role=role,request=reg['request'],bddl=start['bddl'][role],
                seed=start['seed'],screen=reg['screen'],key=reg['trials'][arm])


def motion(start,key,primary):
    return dict(key=key,start=pin(start['screen']['start']),signals=primary['signals'],sim_us=primary['sim_us'],
                delivered=[b['applied'] for b in primary['blocks']],
                **{k:primary[k] for k in ('commands','states','raw')})


def replay_token(start,key,primary):
    # Same exact motion/interval proof as vla_diag_rua_lift_runtime.replay; no verdict as input.
    return dict(commands=primary['commands'],attested=pin([pin(motion(start,key,primary)),primary['blocks']]))


def check_physics(start,role,reg,arm,unit,trace):
    key = reg['trials'][arm]
    require(set(unit)=={'primary','replay','separate_process'} and unit['separate_process'] is True,
            'no independent replay')
    p,r = unit['primary'],unit['replay']
    require(set(p)=={'commands','raw','states','first','blocks','sim_us','signals'} and
            type(p['sim_us']) is int and p['sim_us']==N*50000 and p['commands']==trace['commands'][arm]
            and all(valid(p[k]) for k in ('commands','raw','states')), 'bad tape or sim clock')
    first = p['first']
    require(lift.view.verify(first,key,reg['screen'],pin(first))['admitted'] and
            first['reference']==lift.view.project(start['screen'])==first['observed'], 'wrong first image')
    require(trace['rounds'][0]['captures'][arm]['channels'][:2]==[start['screen']['rgb'][k] for k in VIEWS],
            'actual first packet differs from accepted screen')
    dispatched = [t['dispatch'][arm] for t in trace['rounds'][:N//H]]
    for block,row in zip(p['blocks'],dispatched,strict=True):
        require(set(block)=={'applied','axes','grip','state','contacts'} and all(map(valid,block.values()))
                and row['block']==block['applied'], 'inconsistent actuator slice')
    require(set(r)=={'replayed','attested','replay_ns'} and type(r['replay_ns']) is int and
            0<r['replay_ns']<LIMIT_NS and r['replayed']==pin(motion(start,key,p)) and
            r['attested']==replay_token(start,key,p)['attested'], 'independent motion disagreement')
    grade = lift.judge(p['signals'],role)
    writers = [dict(writer='skill' if row['writer']=='motor' else 'direct') for row in dispatched]
    returns = lift.transitions(p['signals'],role,writers,H)
    loaded = [x for x in returns if x['loaded'] and x['next']=='direct']
    return dict(grade=grade,loaded_to_brain=len(loaded),lost_load_next=sum(x['no_longer_loaded_next'] for x in loaded))


def recount(start, plan, plan_pin, evidence, seal):
    model = plan['jobs'][0]
    require(pin(plan)==plan_pin and encode(plan)==encode(design(start,model['brain'],model['motor'],model['reports']))
            and set(evidence)=={'plan','sessions'} and evidence['plan']==plan_pin and pin(evidence)==seal
            and len(evidence['sessions'])==4, 'missing quartets, wrong plan or commitment')
    sessions,seen = [],set()
    for role,(reg,session) in enumerate(zip(plan['jobs'],evidence['sessions'],strict=True)):
        require(set(session)=={'control','physical'} and set(session['physical'])==set(ARMS),'missing arm')
        trace = session['control']
        timing = match.audit(reg,trace)
        replayed = {}
        for row in trace['rounds']:
            for c in row['calls']:
                require(c['key'] not in seen and (c['mode'],c['input']) not in seen, 'cross-request reuse')
                seen.update((c['key'],(c['mode'],c['input'])))
        result = {}
        for arm in ARMS:
            unit = session['physical'][arm]
            result[arm] = check_physics(start,role,reg,arm,unit,trace)
            data = unit['primary']
            measured = pin({k:v for k,v in data.items() if k!='first'})
            require(replayed.setdefault(data['commands'],measured)==measured, 'same tape, different physical evidence')
        require((timing['first_action_tick'] is None)==(trace['commands']['fixed']==trace['commands']['adaptive']),
                'fixed/adaptive arm mismatch')
        sessions.append(dict(role=role,transport=timing,result=result))
    return dict(schema=plan['schema'],plan=plan_pin,seal=seal,requests=4,physical_trials=16,
                starts=1,sim_ns=16*N*50_000_000,card=summarize(sessions),sessions=sessions,
                pace=None,leaderboard=None)


def summarize(sessions):
    require([s['role'] for s in sessions]==list(range(4)), 'need four instructions')
    arms = {}
    for arm in ARMS:
        rows = [s['result'][arm] for s in sessions]
        decisions = [s['transport']['arms'][arm] for s in sessions]
        grades = [r['grade'] for r in rows]
        counts = {k:sum(g[k] for g in grades) for k in
                  ('strict','tolerant','nominal20','regrasp','lost_after_done')}
        claims = [d['done'] for d in decisions]
        require(all(x is None for x in claims) or all(type(x) is bool for x in claims), 'partial declarations')
        if claims[0] is None:
            declaration = None
        else:
            declaration = dict(tp=0,fp=0,fn=0,tn=0)
            for answer,g in zip(claims,grades):
                declaration[('t' if answer==g['strict'] else 'f')+('p' if answer else 'n')] += 1
        control = {k:sum(d[k] for d in decisions) for k in ('returns','redelegations','terminal_returns',
                   'to_brain','offered','requested','reclaimed','changed')}
        arms[arm] = dict(**counts,**control,done=declaration,loaded_to_brain=sum(r['loaded_to_brain'] for r in rows),
                         lost_load_next=sum(r['lost_load_next'] for r in rows))
    comparisons = {}
    for base in ('brain','motor','fixed'):
        pairs = [(s['result'][base]['grade']['strict'],s['result']['adaptive']['grade']['strict']) for s in sessions]
        matrix = Counter(pairs)
        comparisons[base] = dict(failure_opportunities=matrix[False,False]+matrix[False,True],
                                 rescued=matrix[False,True], at_risk=matrix[True,False]+matrix[True,True],
                                 harmed=matrix[True,False], both_pass=matrix[True,True], neither=matrix[False,False])
    return dict(arms=arms, adaptive_vs=comparisons,
                changed_writer=sum(s['transport']['first_writer_tick'] is not None for s in sessions),
                changed_action=sum(s['transport']['first_action_tick'] is not None for s in sessions))


def select(name):
    s, = [s for s in lift.catalog()['starts'] if s['id']==name]
    return s


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    p.add_argument('pin')
    p.add_argument('evidence',type=Path)
    p.add_argument('seal')
    args = p.parse_args()
    plan = lift.read(args.plan)
    print(json.dumps(recount(select(plan['quartet']),plan,args.pin,lift.read(args.evidence),args.seal),
                     sort_keys=True,allow_nan=False))
