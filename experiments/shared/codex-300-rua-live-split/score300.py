"""Summarize a closed live panel. The old physical arms supply counterfactuals only."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import audit300 as audit
import peer300 as peer
from plan300 import api,pin,h,need,public

OUTCOMES = ('strict','witnessed','low_impact')


def flags(q,row,panel):
    goal,initial = q['goal'],q['initial']
    receipt = row['receipt']
    ds = [x['value'] for x in receipt['decisions']]
    state = panel['keep']['start']
    first = ds[0]
    second = ds[1] if len(ds)>1 else None
    flip = first=='true'
    valid = second in api.VALUES
    retry_ok = (state=='ready' and first=='false') or (state=='wrong_bin' and flip)
    dest_ok = valid and (second=='true')==(goal[-1]=='r')
    live = receipt['outcome']
    need(valid==(live is not None) and {a['start'] for a in panel.values()}=={state},'invalid state or censored arm')
    out = dict(retry=flip,hold=first=='false',invalid_first=first=='INVALID',invalid_second=second=='INVALID',
               first_ok=retry_ok,second_ok=dest_ok,command_ok=retry_ok and dest_ok,
               second_asked=second is not None,basket=second=='true',first_resolved=state in ('ready','wrong_bin'),
               retried_ready=state=='ready' and flip,missed_wrong=state=='wrong_bin' and first=='false')
    for key in ('a560','a_lost','second_carry_a','carry_b','unavailable','other_run3','touched','light_touch',
                'strict_not_witnessed'):
        out[key] = valid and live[key]
    out.update(ever=valid and live['first_strict'] is not None,lost=valid and live['lost'] is True,
               followed20=valid and live['strict20'] is True)
    for metric in OUTCOMES:
        held = panel['keep'][metric]
        hit = valid and live[metric]
        # Did a retry help relative to holding with the *same* B destination?
        hold_b = 'keep' if (second=='true')==(initial[-1]=='r') else 'reroute_b'
        without = panel[hold_b][metric] if valid else None
        possible = any(v[metric] for v in panel.values())
        # Opportunity: confirmed wrong placement where retry with the requested B would work and hold would not.
        correct_b = 'keep' if goal==initial else 'reroute_b'
        fix_b = 'regrasp_a' if goal==initial else 'both'
        chance = state=='wrong_bin' and panel[fix_b][metric] and not panel[correct_b][metric]
        out.update({metric:hit,'correct_'+metric:hit and retry_ok and dest_ok,'possible_'+metric:possible,
            'initial_'+metric:held,'gain_'+metric:hit and not held,'loss_'+metric:held and not hit,
            'invalid_loss_'+metric:held and not valid,'retry_gain_'+metric:valid and flip and hit and not without,
            'retry_loss_'+metric:valid and flip and without and not hit,'rescuable_'+metric:chance,
            'rescued_'+metric:chance and flip and dest_ok and hit,'declined_'+metric:chance and first=='false',
            'bad_second_'+metric:chance and flip and not dest_ok})
    need(all(type(v) is bool for v in out.values()),'non-boolean count')
    return state,out


def stats(xs):
    if not xs:
        return dict(n=0,total=0,median=None,p95=None)
    seq = sorted(xs)
    return dict(n=len(seq),total=sum(seq),median=median(seq),p95=seq[(95*len(seq)-1)//100])


def timing(rows,log):
    receipts = [r['receipt'] for r in rows]
    per = lambda x,k:stats([r[k] for r in x])
    return dict(unit='ns',reset=per(rows,'reset_ns'),total_including_reset_judge=per(rows,'elapsed_ns'),
                sim=stats([r['simulated_us']*1000 for r in receipts]),control_wall=per(receipts,'wall_ns'),
                control_minus_sim=stats([r['wall_ns']-r['simulated_us']*1000 for r in receipts]),
                judge=per(receipts,'judge_ns'),command_blocks=stats([sum(g['elapsed_ns'] for g in r['returns'])
                    for r in receipts]),worker_per_call=per(log['calls'],'local_ns'),
                **{k:stats([sum(d[k] for d in r['decisions']) for r in receipts])
                   for k in ('camera_ns','wait_ns','ready_ns')})


def summarize(records):
    need(records and len(records)%4==0,'incomplete pairs')
    slots = sorted({s for s,g,b in records})
    keys = set(next(iter(records.values()))[1])
    need({(s,g,b) for s in slots for g in h.base.GOALS for b in h.base.GOALS}==set(records) and
         all(set(v)==keys and st in h.judge.STATES for st,v in records.values()),'unmatched conditions')
    def count(group):
        return dict(n=len(group),**{k:sum(v[k] for v in group) for k in sorted(keys)})
    out = count([v for st,v in records.values()])
    for m in OUTCOMES:
        need(out[m]==out['initial_'+m]+out['gain_'+m]-out['loss_'+m] and out[m]<=out['possible_'+m],
             'unbalanced recovery or exceeded physical capacity')
    groups = {st:count([v for state,v in records.values() if state==st]) for st in h.judge.STATES}
    metrics = ('first_ok','second_ok','command_ok',*OUTCOMES,'correct_witnessed','possible_witnessed')
    coverage = {}
    for k in metrics:
        both = [(s,g) for s in slots for g in h.base.GOALS if all(records[s,g,b][1][k] for b in h.base.GOALS)]
        opposite = sum(all(records[s,g,b][1][k] for g in h.base.GOALS) for s in slots for b in h.base.GOALS)
        coverage[k] = dict(same_instruction_both_starts=len(both),same_prefix_both_instructions=opposite,
                           all_four=sum(all((s,g) in both for g in h.base.GOALS) for s in slots))
    return dict(starts=len(slots),pairs=2*len(slots),total=out,by_state=groups,paired=coverage)


def load(name):
    b = (HERE/name).read_bytes()
    if name.endswith('.gz'):
        b = gzip.decompress(b)
    obj = json.loads(b)
    need(b.replace(b'\r\n',b'\n')==api.wire.encode(obj)+b'\n','noncanonical evidence')
    return obj


def report(phase):
    need(phase in ('dev','transfer'),'no scores for control')
    rows = load(phase+'.json.gz')
    proc = load(phase+'-peer.json.gz')
    evidence = audit.audit(rows,phase)
    anchor = peer.gate(load('gate.json'),'90fe64583cdf75ce0adb5bb7e5d0e151d811218ca28c956c3819b1d251666b14')
    peer_info = peer.check(rows,proc,anchor)
    bank = audit.reference()
    tab = h.judge.grid(bank[:32] if phase=='dev' else bank[32:])
    records = {}
    for row in rows:
        q = public()[row['index']]
        key = q['slot'],q['goal'],q['initial']
        need(key not in records,'repeat')
        records[key] = flags(q,row,tab[key])
    need(set(records)==set(tab),'missing decision')
    return dict(phase=phase,physical=evidence,model=peer_info,peer=pin(proc),timing=timing(rows,proc),
                **summarize(records))


if __name__=='__main__':
    result = report(sys.argv[1])
    print(api.wire.encode(result).decode())
