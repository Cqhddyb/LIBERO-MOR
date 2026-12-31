"""Execution-only card: measured vs missing public x, native vs attenuated OSC.

For deterministic open-loop heads with explicitly supplied target and placement
slot, NOT end-to-end perception, realtime control, or an agent leaderboard.
Python 3.10+ standard library. Receipts cannot authenticate their own producer.
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import vla_diag_rua_execution_probe as probe
from vla_diag_rua_authority_card import SHARED, encode, external, need, parent, pin, references, task, valid

SCHEMA = 'alignment-frame-conditioned-v1'
MODES = probe.MODES
LABELS = ('原生执行','缺失末端 x','推移衰减','缺失 + 衰减')
BUCKETS = ('untouched','short','overshoot','other_gate','strict')
TICKS = task.TICKS


def manifest(indices,policy):
    """Commit the policy and qualified starts BEFORE inference; keys are attempt identities."""
    need(valid(policy) and type(indices) is list and len(indices)>=2 and
         all(type(i) is int and 0<=i<96 for i in indices) and sorted(set(indices))==indices,'invalid roster')
    roster = []
    for i in indices:
        doc = references()[i]
        need(parent.recount(doc,i)['status']=='paired','ineligible reset')
        requests = [task.generate(i,j)[0]['request'] for j in (0,1)]
        roster.append(dict(index=i,start=pin(doc['screens'][0]['start']),requests=requests,
                           keys=[pin([SCHEMA,policy,q,m]) for q in requests for m in MODES]))
    return dict(schema=SCHEMA,policy=policy,roster=roster,modes=list(MODES),input='oracle-target-slot+initial-eef-x-um',
                gain=[probe.START,probe.END,0.5],channel=0,hz=20,ticks=TICKS,wall_ns=task.WALL_NS)


def inspect_actions(mode,proposal,writes):
    """Call at the trusted host, not on self-reported JSON. Keep these raw bytes private."""
    changes = probe.check(mode,proposal,writes)
    return dict(proposal=sha256(proposal).hexdigest(),changed=changes,written=sha256(writes).hexdigest(),
                prefix=sha256(writes[:28*probe.START]).hexdigest())


def stage(strict,touched,signed):
    if strict:
        return 'strict'
    if not touched:
        return 'untouched'
    return 'short' if signed < -20000 else 'overshoot' if signed > 20000 else 'other_gate'


def check(row,key,start,j,mode):
    need(type(row) is dict and set(row)=={'key','x_um','step','motion','route','replayed','wall_ns','replay_ns'}
         and row['key']==key,'unknown/missing attempt or wrong key')
    x,step,m,r = (row[k] for k in ('x_um','step','motion','route'))
    observed = probe.observe(mode,x)
    need(set(step)=={'sent','prefix','states90','state91'} and all(valid(v) for v in step.values()) and
         row['replayed']==pin([x,step,m]),'no independent matching replay')
    need(set(r)=={'observed_um','proposal','written','changed'} and encode(r['observed_um'])==encode(observed)
         and valid(r['proposal']) and r['written']==step['sent']==m['commands'],'mismatched input or write')
    ticks = r['changed']
    need(type(ticks) is list and all(type(t) is int and probe.START<=t<probe.END for t in ticks) and
         ticks==sorted(set(ticks)) and bool(ticks)==(r['written']!=r['proposal']) and
         (mode in ('attenuated','combined') or not ticks),'unregistered dose')
    record = dict(key=key,motion=m,wall_ns=row['wall_ns'],replay_ns=row['replay_ns'],replayed=pin(m))
    arm = 'idle' if m['commands']==parent.audit.IDLE else ('move-a' if not j else 'move-b')
    decision = parent.audit.recount_arm(record,key,start,arm)[j]
    sign = 1 if (start['gap_um']>0)==(j==0) else -1
    residual = decision['final_target_error_um']
    touched = decision['first_target'] is not None
    return dict(mode=mode,direction=sign,strict=decision['strict'],low_impact=decision['low_impact'],
                touched=touched,first_touch=decision['first_target'],protected=decision['other_ticks']>0,
                relation20=decision['relation20'],released20=decision['released20'],safe=decision['safe'],
                first_strict=decision['first_strict20'],lost=decision['lost_at_end'],
                progress_um=abs(start['gap_um'])+sign*residual,
                world_um=residual,signed_um=sign*residual,stage=stage(decision['strict'],touched,sign*residual),
                changed_ticks=len(ticks),control_ns=row['wall_ns'],replay_ns=row['replay_ns'],sim_us=m['sim_us'])


def pairs(doc,plan_pin,seal):
    need(set(doc)=={'plan','trials'} and pin(doc['plan'])==plan_pin and pin(doc)==seal,'unsealed inputs')
    plan,rows = doc['plan'],doc['trials']
    ids = [s['index'] for s in plan['roster']]
    need(encode(manifest(ids,plan['policy']))==encode(plan) and type(rows) is list and len(rows)==len(ids)*8,
         'roster drift or missing physical trials')
    output = []
    for n,s in enumerate(plan['roster']):
        i = s['index']
        start = references()[i]['screens'][0]['start']
        group = rows[n*8:(n+1)*8]
        need(len({r['x_um'] for r in group})==1,'role- or treatment-dependent sensor')
        same_command = {}
        for j in (0,1):
            job = task.generate(i,j)[0]
            four = group[4*j:4*j+4]
            trial = dict(index=i,role=j,surface=job['room'],pair='+'.join(job['items'][:2]),target=job['semantic'][0])
            values = []
            for k,(mode,r) in enumerate(zip(MODES,four,strict=True)):
                v = check(r,s['keys'][4*j+k],start,j,mode)
                values.append(v)
                m = r['motion']
                identity = pin([m['raw'],m['signals'],m['states'],r['step']])
                need(same_command.setdefault(m['commands'],identity)==identity,'same tape, different physics')
            diff = []
            for a,b in zip(four[:2],four[2:],strict=True):
                need(a['route']['proposal']==b['route']['proposal'] and
                     all(a['step'][k]==b['step'][k] for k in ('prefix','states90')) and
                     a['motion']['signals'][:probe.START]==b['motion']['signals'][:probe.START],
                     'changed proposal or pre-intervention physics')
                changed = a['step']['state91']!=b['step']['state91']
                need(not changed or probe.START in b['route']['changed'],'changed before first altered command')
                diff.append(changed)
            output.append(dict(**trial,direction=values[0]['direction'],values=values,
                          different_proposal=four[0]['route']['proposal']!=four[1]['route']['proposal'],
                          state_changes=diff))
    return output


def transition(a,b):
    need(len(a)==len(b)>0 and all(type(v) is bool for v in a+b),'missing decision')
    counts = Counter(zip(a,b))
    return dict(n=len(a),kept=counts[True,True],lost=counts[True,False],gained=counts[False,True],
                neither=counts[False,False],delta=sum(b)-sum(a))


def contrasts(vectors):
    c,m,a,b = vectors
    cm,ab,ca,mb,cb = [transition(left,right) for left,right in ((c,m),(a,b),(c,a),(m,b),(c,b))]
    # Two roles per reset, equal weight per reset. Integer fractions, not independent trials.
    return dict(missing_native=cm,missing_attenuated=ab,attenuation_observed=ca,attenuation_missing=mb,
                both=cb,missing_effect=[cm['delta']+ab['delta'],2*len(c)],
                attenuation_effect=[ca['delta']+mb['delta'],2*len(c)],
                interaction=[mb['delta']-ca['delta'],len(c)])


def describe(values):
    counts = Counter(v['stage'] for v in values)
    flags = ('strict','low_impact','touched','protected','relation20','released20','safe','lost')
    return dict(n=len(values),**{k:sum(v[k] for v in values) for k in flags},
                stages={k:counts[k] for k in BUCKETS},negative_world=sum(v['world_um']<0 for v in values),
                median_world_um=median(v['world_um'] for v in values),median_signed_um=median(v['signed_um'] for v in values),
                median_abs_um=median(abs(v['world_um']) for v in values),
                **{k:sum(v[k] for v in values) for k in ('control_ns','replay_ns','sim_us','changed_ticks')})


def summarize(rows):
    return {m:describe([r['values'][k] for r in rows]) for k,m in enumerate(MODES)}


def report(doc,plan_pin,seal):
    rows = pairs(doc,plan_pin,seal)
    both,per_reset = Counter(),[]
    for i in range(0,len(rows),2):
        counts = {m:sum(r['values'][k]['strict'] for r in rows[i:i+2]) for k,m in enumerate(MODES)}
        both.update({m:int(counts[m]==2) for m in MODES})
        c,m,a,b = [counts[k] for k in MODES]
        per_reset.append(dict(index=rows[i]['index'],successes=counts,interaction=[b-m-a+c,2]))
    strict = [[r['values'][k]['strict'] for r in rows] for k in range(4)]
    groups = {key:{str(t):summarize([r for r in rows if r[key]==t]) for t in sorted({r[key] for r in rows})}
              for key in ('surface','pair','direction')}
    card = dict(schema=SCHEMA,plan=plan_pin,projection=seal,policy=doc['plan']['policy'],resets=len(rows)//2,
                requests=len(rows),episodes=len(rows)*4,replay_matches=len(rows)*4,prefix_matches=len(rows)*2,
                changed_on_first_step=sum(sum(r['state_changes']) for r in rows),
                changed_proposals_on_missing=sum(r['different_proposal'] for r in rows),
                arms=summarize(rows),both_roles=dict(both),by_reset=per_reset,by=groups,contrasts=contrasts(strict))
    return card,rows


def example():
    sys.path.insert(0,str(SHARED/'codex-372-rua-frame-transfer'))
    import read372 as a
    p = a.lock()
    need(pin(p)=='82250249bbb4b940bae2f434b7f9f303b49728e6d07c08c8abb171ea3d963d19','changed study')
    part = a.verify(p,'pilot')
    need(pin(part)=='3a9cf01ca634db79ffd81cbdeeba3440c2e3dc362da6fdaa9b3925fc1f92406e','pilot drift')
    # Only this registered block is complete. Do not silently drop the censored tail case.
    plan = manifest(list(a.PHASES['pilot']),a.FIT)
    trials = [dict(row,route={k:v for k,v in row['route'].items() if k!='branch'}) for row in part['records']]
    return dict(plan=plan,trials=trials)


def table(rows):
    stream = io.StringIO(newline='')
    writer = None
    for r in rows:
        for v in r['values']:
            d = {k:r[k] for k in ('index','role','surface','pair','target','different_proposal')}
            d.update(v)
            if writer is None:
                writer = csv.DictWriter(stream,fieldnames=list(d),lineterminator='\n')
                writer.writeheader()
            writer.writerow(d)
    return stream.getvalue().encode('ascii')


def html(card):
    n,z = card['requests'],card['resets']
    out = ['''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>动作执行诊断 · 本体缺失与推移偏差</title>
<style>body{margin:auto;padding:4vw;max-width:1060px;color:#142b3d;background:#f6f7f4;font:16px/1.65 system-ui,sans-serif}h1{font-size:clamp(24px,4vw,42px);line-height:1.25}h2{margin:2rem 0 .5rem;font-size:1.25rem}b{color:#06766a}section{background:white;padding:1rem;border-radius:12px;overflow:auto}table{border-collapse:collapse;width:100%;white-space:nowrap;font-variant-numeric:tabular-nums}td,th{text-align:right;border-bottom:1px solid #dfe7eb;padding:9px}td:first-child,th:first-child{text-align:left}th{font-size:14px;color:#476275}small,footer{font-size:14px;color:#486173}footer{margin:2rem 0;overflow-wrap:anywhere}i{background:#0d8479;height:6px;border-radius:6px;display:block}</style>
<body><b>VLA-Diag　/　动作执行对照</b><h1>选对了目标，动作还能完成吗？</h1>''',
           f'<p>{z} 个起点 · {n} 条定向请求 · {4*n} 次执行及独立回放。已提供目标与位置档，不含视觉识别和委托决策。',
           '每个起点含两条相反指令；双向通过要求同一起点两条均严格成功。</p>',
           '<section><table><tr><th>条件<th>严格成功<th>低影响<th>双向通过<th>触及目标<th>末窗释放对齐<th>终态深度绝对误差中位数']
    for mode,label in zip(MODES,LABELS):
        r = card['arms'][mode]
        w = 100*r['strict']/n
        out.append(f"<tr><td>{label}<td><b>{r['strict']}/{n} · {w:.1f}%</b><i style='width:{w:.2f}%'></i>"
                   f"<td>{r['low_impact']}<td>{card['both_roles'][mode]}/{z}<td>{r['touched']}<td>{r['released20']}"
                   f"<td>{r['median_abs_um']/1000:.2f} mm")
    out.append('</table></section><h2>同一请求的成败变化</h2><section><table><tr><th>对照 → 干预<th>保持成功<th>失去成功<th>转为成功<th>均失败<th>净变化')
    for key,label in [('missing_native','原生 → 缺失'),('missing_attenuated','衰减 → 双扰动'),
                      ('attenuation_observed','原生 → 衰减'),('attenuation_missing','缺失 → 双扰动'),('both','原生 → 双扰动')]:
        x = card['contrasts'][key]
        out.append(f"<tr><td>{label}<td>{x['kept']}<td>{x['lost']}<td>{x['gained']}<td>{x['neither']}<td>{100*x['delta']/n:+.1f} pp")
    out.append('</table></section><p>双扰动下的非加性也可能来自成功率下限，不能据此认定模型存在某种内部机制。</p>')
    out.append('<h2>失败发生在哪里？</h2><section><table><tr><th>条件<th>未触及目标<th>推移不足<th>过冲<th>已进入深度带但未通过<th>严格成功')
    for mode,label in zip(MODES,LABELS):
        out.append('<tr><td>'+label+''.join('<td>'+str(card['arms'][mode]['stages'][k]) for k in BUCKETS))
    out.append('</table></section><small>先检查是否接触，后按指令方向看末态相对参照初始深度的 ±20 mm 区间。误差小并不能替代释放、保持和安全。</small>')
    out.append('<h2>工作面与方向</h2><section><table><tr><th>分组 · 严格成功'+''.join('<th>'+label for label in LABELS))
    for key in ('surface','pair','direction'):
        for name,stats in sorted(card['by'][key].items()):
            desc = ('世界 x 正向' if name=='1' else '世界 x 负向') if key=='direction' else name
            out.append('<tr><td>'+escape(desc)+''.join(f"<td>{stats[m]['strict']}/{stats[m]['n']}" for m in MODES))
    out.extend(['</table></section>',f"<p>缺失读数后 {card['changed_proposals_on_missing']}/{n} 条提案改变。",
                f"{card['prefix_matches']}/{2*n} 对在最初 90 拍一致，{card['changed_on_first_step']} 对在首个施加点后状态不同。</p>",
                '<footer>这是停表控制下的执行诊断，不是端到端成绩。报告复核宿主记录，不能独自认证采集。',
                f"<br>计划 {card['plan']}<br>证据 {card['projection']}</footer></body></html>\n"])
    return ''.join(out).encode('utf8')


def products(card,rows):
    return {'card.json':encode(card)+b'\n','episodes.csv':table(rows),'report.html':html(card)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--register',type=int,nargs='+',metavar='INDEX')
    mode.add_argument('--example',action='store_true',help='verified pilot only, NOT the partial panel')
    mode.add_argument('--ledger',type=Path)
    cli.add_argument('--policy')
    cli.add_argument('--plan')
    cli.add_argument('--seal')
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument('--out',type=Path)
    dest.add_argument('--verify',type=Path)
    args = cli.parse_args()
    if args.register:
        need(not any((args.out,args.verify,args.seal,args.plan)),'registration only')
        doc = manifest(args.register,args.policy)
        print(encode(doc).decode())
        print('plan',pin(doc),file=sys.stderr)
        return
    need(args.policy is None,'--policy requires --register')
    if args.example:
        need(args.seal is None and args.plan is None,'not an external run')
        doc = example()
        card,rows = report(doc,pin(doc['plan']),pin(doc))
    else:
        need(valid(args.seal) and valid(args.plan),'require plan and projection SHA-256')
        card,rows = report(external(args.ledger),args.plan,args.seal)
    if not args.out and not args.verify:
        print(json.dumps(card,indent=2,sort_keys=True))
        return
    files = products(card,rows)
    if args.out:
        args.out.mkdir(exist_ok=False)
        for name,data in files.items():
            with (args.out/name).open('xb') as out:
                out.write(data)
    else:
        need({p.name for p in args.verify.iterdir()}==set(files),'unexpected artifacts')
        for name,data in files.items():
            need((args.verify/name).read_bytes().replace(b'\r\n',b'\n')==data,'changed '+name)
    print('projection',card['projection'],'card',pin(card),'strict',[card['arms'][m]['strict'] for m in MODES])


if __name__=='__main__':
    main()
