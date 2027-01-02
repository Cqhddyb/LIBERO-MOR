"""Independent reconstruction for the public all-MOVE run, not a general call-log parser."""
from collections import Counter
from decimal import Decimal, ROUND_CEILING, localcontext
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
S = HERE.parent
LOCK,LIVE = 'lockstep','pace_budgeted_realtime'
RAW = '567473b7f1adaf3c9b1b73c03443cd2f4c6bbf447eee1a93ac1064fc72f2b816'


def check(ok,why):
    if not ok:
        raise ValueError(why)


def read(path,key=None):
    b = path.read_bytes().replace(b'\r\n',b'\n')
    check(not key or sha256(b).hexdigest()==key,'input changed')
    return json.loads(b)


def walk(row,h):
    """Enumerate waits compatible with published precision, then deliver one MOVE at a time."""
    c = row['counts']
    n = len(row['latency_ms'])
    check(n==c['accepted_moves'] and not (c['rejected'] or c['stop'] or c['hold_ticks']), 'not the archived policy')
    partial = {()}
    for ms in row['latency_ms']:
        waits = {0}
        if row['track']==LIVE:
            waits = set()
            for direction in (-1,1):
                bound = Decimal(str(ms))+direction*Decimal('0.0005')
                waits.add(max(0,int((min(bound,Decimal(2500))/50).to_integral_value(rounding=ROUND_CEILING))-1))
        partial = {p+((min(w,h-s),min(20,max(0,h-s-w))),) for p in partial
                   for s in [sum(a+b for a,b in p)] if s<h for w in waits}
    good = {tuple(b for _,b in p) for p in partial if sum(a for a,_ in p)==c['delay_ticks'] and
            sum(b for _,b in p)==c['tool_ticks'] and sum(a+b for a,b in p)==h}
    check(len(good)==1,'missing or ambiguous delivery')
    seq, = good
    z=Counter(dict(calls=n,horizon=h,strict=int(row['strict']),grasped=int(row['grasped']),
                   worker_us=int(Decimal(str(row['wall_ms']))*1000),full=seq.count(20),zero=seq.count(0),
                   partial=sum(0<x<20 for x in seq),missing_ticks=sum(20-x for x in seq)))
    z.update({k:v for k,v in c.items() if k not in ('unique_responses','adjacent_repeats')})
    return dict(z)


def rebuild():
    core = read(S/'vla-diag-four-suite-core-probes/manifest_vla_diag_core_v1.json',
                '8fd71c1da21d201215eada5bb64d7fe5bd855707df24a4a3e6bc2570872bf745')
    path = S/'codex-024-rua'
    data = read(path/'pairs.json',RAW)
    original = read(path/'summary.json')
    check(original['ledger_sha256']==RAW and original['cpu_exact']==78,'original receipt')
    eps = {e['episode_id']:e for e in core['episodes']}
    rows = {(r['track'],r['episode_id']):r for r in data['rows']}
    ids = sorted(k for t,k in rows if t==LOCK)
    check(len(rows)==78 and len(ids)==39 and all(rows[LOCK,k]['handover']==rows[LIVE,k]['handover'] for k in ids),
          'tool pair inventory')
    results = {k:tuple(walk(rows[t,k],eps[k]['max_steps']) for t in (LOCK,LIVE)) for k in ids}
    def stats(keys):
        x,y = zip(*(results[k] for k in keys),strict=True)
        def totals(records):
            sums = {i:sum(q[i] for q in records) for i in records[0]}
            sums['episodes_with_truncated_move'] = sum(q['full']!=q['accepted_moves'] for q in records)
            sums['worker_ms_per_call'] = sums['worker_us']/(sums['calls']*1000)
            sums['inference_over_budget'] = sums['worker_us']/(50000*sums['horizon'])
            sums['charged_delay_s'] = sums['delay_ticks']/20
            sums['sim_budget_s'] = sums['horizon']/20
            return sums
        l,r = totals(x),totals(y)
        # Average the two offset orders instead of using the reader's formula.
        change = r['worker_us']-l['worker_us']
        first = last = Decimal(0)
        less,cheaper,slower,same = 0,0,0,0
        for a,b in zip(x,y,strict=True):
            na,nb = a['calls'],b['calls']
            wa,wb = a['worker_us'],b['worker_us']
            first += Decimal(wa)*nb/na-wa
            last += wb-Decimal(wb)*na/nb
            less += nb<na
            cheaper += wb<wa
            slower += wb<wa and wb*na>=wa*nb
            same += a['strict']==b['strict']
        n = (first+last)/2
        return dict(conditions=len(keys),starts=len({eps[k]['seed'] for k in keys}),lockstep=l,pace=r,
                    delta_worker_us=change,count_component_us=float(n),mean_component_us=float(change-n),
                    fewer_calls=less,less_worker_time=cheaper,less_time_not_faster=slower,same_strict=same)
    def split(field):
        return {str(v):stats([k for k in ids if eps[k][field]==v]) for v in {eps[k][field] for k in ids}}
    def encode(d):
        return json.dumps(d,sort_keys=True,separators=(',',':')).encode('ascii')
    with localcontext() as ctx:
        ctx.prec = 64
        all_rows = stats(ids)
        for name,mode in [('lockstep',LOCK),('pace',LIVE)]:
            prior = original['tracks'][mode]
            cur = all_rows[name]
            check(all(cur[k]==prior[k] for k in cur.keys() & prior.keys()) and cur['horizon']==prior['ticks'] and
                  round(cur['worker_us']/1000,3)==prior['wall_ms'],'original time, calls or outcomes changed')
        return dict(schema='pose-tool-move-budget-v1',ledger_sha256=RAW,manifest=core['manifest_sha256'],
                    actor_commitment=sha256(encode(data['agent'])).hexdigest(),all=all_rows,by_probe=split('probe'),
                    by_horizon=split('max_steps'),by_task=split('task_uid'),policy_reruns=0,
                    whole_episode_wall_s=None,round_trip_s=None)


def audit(doc):
    def encode(d):
        return json.dumps(d,sort_keys=True,allow_nan=False)
    check(encode(doc)==encode(rebuild()),'independent recount failed')


if __name__=='__main__':
    audit(read(HERE/'report.json'))
    print('Reconstructed MOVE delivery, delay conservation and both change components for each panel.')
