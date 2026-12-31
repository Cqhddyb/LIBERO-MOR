"""Direct vs Hybrid, paired *within* a reset and an instruction. Python 3.10+, stdlib.

This is a reader for trusted host projections, not a simulator, replay engine or
checkpoint authenticator. No code or file paths from a submitted JSON are run.
"""
import argparse
import csv
from functools import lru_cache
import gzip
from html import escape
import io
import json
from math import ceil
from pathlib import Path
import random
import sys

SHARED = Path(__file__).resolve().parents[1]/'experiments/shared'
sys.path.insert(0,str(SHARED/'codex-367-atlas-depth-alignment'))
import tail367 as parent
from plan367 import encode,need,pin,read,task,valid

SCHEMA = 'alignment-authority-card-v1'
MODES = ('direct','hybrid')
DURATIONS = ('control','acquisition','brain_wait','skill_wait','dispatch','brain_compute','skill_compute')


@lru_cache(None)
def references():
    docs = parent.originals()+read(parent.HERE/'tail-11-95.json.gz')
    need(pin(docs)=='9e145e3583132e3bb3d4555c085a19ed8872ef4f142ce680fb12c68dc05bc356','changed qualification')
    return docs


def manifest(indices,policy):
    """Freeze BEFORE trials. policy binds both workers, heads, sensor, return rule and revisions."""
    need(valid(policy) and type(indices) is list and len(indices)>=2 and
         all(type(i) is int and 0<=i<96 for i in indices) and sorted(set(indices))==indices,'invalid roster')
    roster = []
    for i in indices:
        d = references()[i]
        need(parent.recount(d,i)['status']=='paired','not qualified')
        initial = d['screens'][0]
        roster.append(dict(index=i,start=pin(initial['start']),front=initial['rgb']['agentview'],
                           requests=[task.generate(i,j)[0]['request'] for j in range(2)]))
    return dict(schema=SCHEMA,policy=policy,roster=roster,hz=20,horizon=task.TICKS,wall_ns=task.WALL_NS,
                camera='one-initial-shared-agentview-256',action='native-7-float32',attempts=1)


def duration(c):
    need(type(c) is dict and set(c)==set(DURATIONS) and all(type(v) is int and v>0 for v in c.values()),
         'unknown durations must not be counted as zero')
    need(c['control']==sum(c[k] for k in DURATIONS[1:5])<task.WALL_NS and
         c['brain_compute']<=c['brain_wait'] and c['skill_compute']<=c['skill_wait'],'invalid clock accounting')


def quadrant(job):
    x,y,_ = job['zones_mm']['slot_'+job['semantic'][0]]
    return 2*(y>0)+(x>-125)


def arm(record,mode,plan,start,j):
    fields = {'mode','request','policy','front','reads','packets','proposals','request_grant','owners',
              'return_reason','clock','motion','replay','status'}
    need(type(record) is dict and set(record)==fields and record['mode']==mode and record['status']=='executed'
         and record['request']==start['requests'][j] and record['policy']==plan['policy'],'trial binding mismatch')
    need(record['front']==start['front'] and type(record['reads']) is int and record['reads']==1 and
         type(record['packets']) is list and len(record['packets'])==2 and valid(record['packets'][0]) and
         record['packets'][0]==record['packets'][1],'unequal deliveries or camera drift')
    p = record['proposals']
    need(type(p) is list and len(p)==2 and type(record['request_grant']) is bool,'need both proposals')
    for v in p:
        need(type(v) is dict and set(v)=={'commands','quadrant'} and valid(v['commands']) and
             (v['quadrant'] is None or type(v['quadrant']) is int and 0<=v['quadrant']<4),'bad proposal')
    duration(record['clock'])
    m = record['motion']
    need(type(m) is dict and set(m)=={'key','start','states','raw','commands','sim_us','signals'} and
         m['start']==start['start'] and all(valid(m[k]) for k in ('key','raw','states','commands')) and
         type(m['sim_us']) is int and m['sim_us']==14000000 and pin(m)==record['replay'],'replay mismatch')
    owners = record['owners']
    need(type(owners) is str and len(owners)==task.TICKS,'incomplete dispatch')
    back = owners.count('S')
    granted = record['request_grant'] and mode=='hybrid'
    need((back>0)==granted and back<task.TICKS and owners=='S'*back+'B'*(task.TICKS-back) and
         (record['return_reason'] in ('cap','feedback','scheduled') if back else record['return_reason'] is None),
         'missing return or incorrect permission')
    if not granted or p[0]['commands']==p[1]['commands']:
        need(m['commands']==p[0]['commands'],'unexpected applied actions')
    i = start['index']
    gap = references()[i]['screens'][0]['start']['gap_um']
    verdict = task.score(m['signals'],gap,j)
    swapped = task.score(m['signals'],gap,1-j)
    mask = verdict['first_mask']
    goal = 1<<j
    first = ('none' if not mask else 'target' if mask==goal else 'simultaneous' if mask&goal else 'protected')
    return dict(strict=verdict['strict'],low_impact=verdict['low_impact'],relation=verdict['relation20'],
                swapped=swapped['strict'],lost=verdict['lost_at_end'],safe=verdict['safe'],
                touched=verdict['first_target'] is not None,protected=verdict['other_ticks']>0,first=first,
                first_target=verdict['first_target'],first_strict=verdict['first_strict20'],
                selected=p[int(granted)]['quadrant'],back=back or None,reason=record['return_reason'],
                at_return=bool(m['signals'][back-1][12]) if back else None,clock=record['clock'])


def inspect_actions(owners,brain,skill,applied):
    """Trusted host only. Compare bytes (even signed zero) before any digest is published."""
    import struct
    from hashlib import sha256
    need(type(owners) is str and len(owners)==task.TICKS and set(owners)<={'S','B'} and
         owners=='S'*owners.count('S')+'B'*owners.count('B') and owners[-1]=='B','unreturned grant')
    width = struct.calcsize('<7f')
    for data in (brain,skill,applied):
        need(type(data) is bytes and len(data)==task.TICKS*width and
             all(-1<=x<=1 for (x,) in struct.iter_unpack('<f',data)),'invalid native action')
    cut = owners.count('S')*width
    need(applied==skill[:cut]+brain[cut:],'not the actual authorized splice')
    changed = [t for t in range(task.TICKS) if applied[t*width:(t+1)*width]!=brain[t*width:(t+1)*width]]
    return dict(proposals=[sha256(b).hexdigest() for b in (brain,skill)],applied=sha256(applied).hexdigest(),
                changed_ticks=len(changed),first_change=changed[0] if changed else None)


def project_trial(plan,index,role,mode,*,front,reads,received,proposals,quadrants,requested,owners,
                  reason,clock,applied,motion,replayed):
    """Construct a 370 row from a completed physical run, not from policy declarations.

    The caller owns acquisition and each receipt. Pass the independently replayed
    motion object, not a reference to the original. This helper never steps physics.
    """
    from hashlib import sha256
    need(type(index) is int and type(role) is int and role in (0,1) and mode in MODES,'bad task binding')
    items = [s for s in plan['roster'] if s['index']==index]
    need(len(items)==1,'unregistered reset')
    start = items[0]
    text = task.generate(index,role)[0]['instruction']
    need(type(front) is bytes and len(front)==256*256*3 and sha256(front).hexdigest()==start['front'],'changed front')
    packet = text.encode('ascii')+b'\n'+front
    need(len(received)==2 and all(type(x) is bytes and x==packet for x in received),'actor delivery mismatch')
    need(len(proposals)==len(quadrants)==2,'missing offer')
    proof = inspect_actions(owners,*proposals,applied)
    need(proof['applied']==motion['commands'] and replayed is not motion and encode(motion)==encode(replayed),
         'unverified dispatch or replay')
    row = dict(mode=mode,request=start['requests'][role],policy=plan['policy'],front=sha256(front).hexdigest(),
               reads=reads,packets=[sha256(x).hexdigest() for x in received],
               proposals=[dict(commands=h,quadrant=q) for h,q in zip(proof['proposals'],quadrants,strict=True)],
               request_grant=requested,owners=owners,return_reason=reason,clock=clock,status='executed',
               motion=motion,replay=pin(replayed))
    arm(row,mode,plan,start,role)
    return row


def pairs(doc,plan_pin,seal):
    need(type(doc) is dict and set(doc)=={'plan','trials'} and pin(doc)==seal and pin(doc['plan'])==plan_pin,
         'wrong independent plan or ledger seal')
    plan = doc['plan']
    expected = manifest([r['index'] for r in plan['roster']],plan['policy'])
    need(encode(expected)==encode(plan) and type(doc['trials']) is list and
         len(doc['trials'])==len(plan['roster'])*4,'incomplete or changed denominator')
    keys,rows,contents = set(),[],{}
    for k,start in enumerate(plan['roster']):
        for j in range(2):
            i = start['index']
            block = doc['trials'][4*k+2*j:4*k+2*j+2]
            d,h = block
            sides = {s:arm(r,s,plan,start,j) for r,s in zip(block,MODES,strict=True)}
            need(all(encode(d[k])==encode(h[k]) for k in ('packets','proposals','request_grant')),
                 'not a permission-only comparison')
            content = (d['front'],task.generate(i,j)[0]['instruction'])
            need(contents.setdefault(d['packets'][0],content)==content,'packet reused for another input')
            for o in block:
                key = o['motion']['key']
                need(key not in keys,'reused receipt')
                keys.add(key)
            changed = d['motion']['commands']!=h['motion']['commands']
            if not changed:
                need(encode(dict(d['motion'],key=''))==encode(dict(h['motion'],key='')),
                     'different physics under identical actions')
            job = task.generate(i,j)[0]
            need(job['request']==d['request'],'role conflict')
            a,b = [int(sides[s]['strict']) for s in MODES]
            rows.append(dict(index=i,role=j,request=d['request'],graph=job['graph'],target=job['semantic'][0],
                             truth=quadrant(job),brain=d['proposals'][0]['quadrant'],skill=d['proposals'][1]['quadrant'],
                             grant=h['request_grant'],changed=changed,delta=b-a,
                             transition=(('both_fail','rescue'),('harm','both_pass'))[a][b],**sides))
    return rows


def example():
    """Only the complete original 369 panel. Never turn an example into an execution permit."""
    sys.path.insert(0,str(SHARED/'codex-369-rua-alignment-authority'))
    import read369 as audit
    records = audit.verify('pilot')+audit.verify('tail')
    raw,comparison = audit.summary(records,audit.TEST)
    expected = manifest(list(audit.TEST),audit.lock())
    by_key = {r['key']:r for r in records}
    trials = []
    for both in comparison:
        for row in both:
            i,j,mode = row['index'],row['role'],row['side']
            r = by_key[audit.key(i,j,mode)]
            roles = [r['brain'],r['skill']]
            clock = dict(zip(DURATIONS,[*r['clock'],*(o['compute_ns'] for o in roles)],strict=True))
            trials.append(dict(mode=mode,request=task.generate(i,j)[0]['request'],policy=expected['policy'],
                               front=r['front'],reads=r['reads'],packets=[o['packet'] for o in roles],
                               proposals=[dict(commands=o['commands'],quadrant=o['head']%4) for o in roles],
                               request_grant=row['requested'],owners=r['owner'],clock=clock,status='executed',
                               return_reason='feedback' if row['reason']=='rise' else row['reason'],
                               motion=r['motion'],replay=r['replay']))
    return dict(plan=expected,trials=trials),raw['seal']


def interval(rows):
    # Exactly two instructions and two permissions per reset. Resample resets, NOT episodes.
    delta = [a['delta']+b['delta'] for a,b in zip(rows[::2],rows[1::2],strict=True)]
    rng = random.Random(370)
    n = len(delta)
    totals = sorted(sum(delta[rng.randrange(n)] for _ in range(n)) for _ in range(10000))
    return dict(unit='paired_reset',resamples=10000,seed=370,denominator=2*n,
                change=sum(delta),lower=totals[249],upper=totals[9749])


def count(rows):
    return dict(n=len(rows),**{k:sum(r['transition']==k for r in rows)
                              for k in ('both_fail','rescue','harm','both_pass')})


def timing(observations):
    total = {k:sum(o['clock'][k] for o in observations) for k in DURATIONS}
    wait = sorted(o['clock']['brain_wait']+o['clock']['skill_wait'] for o in observations)
    return dict(total_ns=total,sim_ns=len(wait)*14000000000,wait_ns=sum(wait),
                wait_p50_ns=wait[ceil(len(wait)*.5)-1],wait_p95_ns=wait[ceil(len(wait)*.95)-1])


def selections(rows):
    reported = [r for r in rows if r['selected'] is not None]
    return dict(reported=len(reported),correct=sum(r['correct'] for r in reported),
                strict_if_correct=sum(r['strict'] and r['correct'] for r in reported),
                touched_if_correct=sum(r['touched'] and r['correct'] for r in reported),
                strict_if_wrong=sum(r['strict'] and not r['correct'] for r in reported))


def report(doc,plan_pin,seal,source=None):
    rows = pairs(doc,plan_pin,seal)
    modes = {}
    for s in MODES:
        obs = [r[s] for r in rows]
        for o,r in zip(obs,rows,strict=True):
            o['correct'] = None if o['selected'] is None else o['selected']==r['truth']
        modes[s] = dict(n=len(rows),**{k:sum(o[k] for o in obs) for k in
                        ('strict','low_impact','relation','swapped','lost','safe','touched','protected')},
                        aligned_not_strict=sum(o['relation'] and not o['strict'] for o in obs),
                        first={k:sum(o['first']==k for o in obs) for k in ('target','protected','simultaneous','none')},
                        both_roles=sum(a['strict'] and b['strict'] for a,b in zip(obs[::2],obs[1::2],strict=True)),
                        selection=selections(obs),timing=timing(obs))
    graphs = []
    for g in sorted({r['graph'] for r in rows}):
        group = [r for r in rows if r['graph']==g]
        rest = [r for r in rows if r['graph']!=g]
        graphs.append(dict(graph=g,**count(group),**{s:sum(r[s]['strict'] for r in group) for s in MODES},
                           leave_out=[sum(r['delta'] for r in rest),len(rest)] if rest else None))
    grants = [r for r in rows if r['grant']]
    changes = [r for r in rows if r['changed']]
    skill = [r for r in rows if r['skill'] is not None]
    card = dict(schema=SCHEMA,plan=plan_pin,projection=seal,host_seal=source,
                evidence='published-369' if source else 'host-declared',starts=len(rows)//2,modes=modes,
                paired=count(rows),interval=interval(rows),graphs=graphs,grants=count(grants),changes=count(changes),
                skill_choice=dict(reported=len(skill),correct=sum(r['skill']==r['truth'] for r in skill)),
                return_counts={k:sum(r['hybrid']['reason']==k for r in grants) for k in ('cap','feedback','scheduled')},
                contact_at_return=sum(r['hybrid']['at_return'] for r in grants),
                delegated_ticks=sum(r['hybrid']['back'] for r in grants))
    return card,rows


def table(rows):
    """One row per request, including losses and trials where the delegate stayed silent."""
    output = io.StringIO()
    writer = None
    for r in rows:
        flat = {k:v for k,v in r.items() if k not in MODES}
        for mode in MODES:
            flat.update({mode+'_'+k:v for k,v in r[mode].items() if k!='clock'})
            flat.update({mode+'_'+k+'_ns':r[mode]['clock'][k] for k in DURATIONS})
        if writer is None:
            writer = csv.DictWriter(output,fieldnames=list(flat),lineterminator='\n')
            writer.writeheader()
        writer.writerow(flat)
    return output.getvalue().encode('utf8')


def fraction(x,n):
    return f'{x}/{n}' if n else '—'


def percent(x,n):
    return f'{100*x/n:.1f}%' if n else '—'


def points(x,n):
    return f'{100*x/n:+.1f}' if x else '0.0'


def slot(i):
    return '—' if i is None else ('左上','左下','右上','右下')[i]


NAMES = {'butter':'黄油','cream_cheese':'奶油奶酪','chocolate_pudding':'布丁','akita_black_bowl':'黑碗'}


def html(c,rows):
    """Static and self-contained; no third-party requests, markup or scripts."""
    n = c['paired']['n']
    reset = c['starts']
    d,h = [c['modes'][s] for s in MODES]
    ci = c['interval']
    paid = c['paired']
    kind = ('Qwen3-VL-8B-Instruct · 视觉原型小脑 · 示教动作头 · kitchen 留出'
            if c['host_seal'] else '评测方提供的配对记录 · 未独立认证模型身份')
    no_success = paid['both_fail']==n
    title = f'允许委托后，{paid["rescue"]} 条由失败变成功，<br>{paid["harm"]} 条由成功变失败'
    if no_success:
        title = f'两种权限下，{n} 个请求都未严格通过'
        if d['selection']['reported']==h['selection']['reported']==n and h['selection']['correct']>d['selection']['correct']:
            title = (f'选对位置的请求从 {d["selection"]["correct"]} 个增加到 {h["selection"]["correct"]} 个，'
                     '<br>但仍没有一次严格成功')
    note = f'配对 95% 区间 [{points(ci["lower"],n)}, {points(ci["upper"],n)}]'
    if paid['rescue']+paid['harm']==0:
        note = '没有成功与失败的翻转，不能据此判定等效'

    def td(values):
        return '<tr>'+''.join('<td>'+escape(str(x))+'</td>' for x in values)+'</tr>'

    def start(headers):
        return '<div class="wrap"><table><thead><tr>'+''.join('<th>'+x+'</th>' for x in headers)+'</tr></thead><tbody>'

    end = '</tbody></table></div>'
    parts = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>VLA-Diag · 委托权限配对报告</title><style>
*{box-sizing:border-box}body{margin:auto;padding:32px 5% 55px;max-width:1150px;background:#f7f8f4;color:#152f37;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
header{border-top:4px solid #123e46;padding-top:20px}h1{font-size:clamp(25px,3.7vw,42px);line-height:1.25;margin:20px 0 10px;letter-spacing:-.025em}
h2{font-size:21px;line-height:1.4;margin:28px 0 8px}small,.muted,footer{color:#53666c;font-size:14px}p{margin:7px 0 12px}
.brand{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;font:700 13px/1.5 monospace;letter-spacing:.08em;color:#006659}
.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;border-top:1px solid #c8d2cf;border-bottom:1px solid #c8d2cf;padding:16px 0;margin:18px 0}
.metrics b{display:block;font-size:clamp(24px,4vw,38px);letter-spacing:-.025em}.metrics small{display:block}
.good{color:#006b5d}.bad{color:#a14425}.wrap{overflow-x:auto;margin:10px 0 12px}
table{width:100%;border-collapse:collapse;white-space:nowrap;text-align:right;background:white;font-size:14px}
th,td{padding:10px 12px;border-bottom:1px solid #dbe0dd}th{font-weight:600;color:#fafefb;background:#20434b}td:first-child,th:first-child{text-align:left}tr:hover td{background:#ecf4ee}
.trail{display:flex;align-items:stretch;gap:3px;margin:10px 0 6px;height:15px}.trail span{display:block}
.key{display:flex;gap:10px 24px;flex-wrap:wrap;font-size:14px}.key i{display:inline-block;width:10px;height:10px;margin-right:7px}
summary{cursor:pointer;color:#006659;font-weight:bold;padding:10px 0}footer{border-top:1px solid #c8d2cf;margin-top:28px;padding-top:12px}code{font-size:12px;overflow-wrap:anywhere}
@media(max-width:620px){body{padding:15px 4%}th,td{padding:7px}.metrics{grid-template-columns:1fr 1fr;gap:10px}.metrics div:last-child{grid-column:span 2}.metrics b{font-size:26px}}
@media print{body{background:white;padding:0;font-size:11pt}table,header,.metrics{break-inside:avoid}th{color:black}th,td{font-size:9pt;padding:5px}h2{break-after:avoid}.wrap{overflow:visible}details{display:none}}
</style><body><header><div class="brand"><span>VLA-DIAG &nbsp;/&nbsp; RUA</span><span>RECIPROCAL ALIGNMENT &nbsp;·&nbsp; 20 Hz</span></div>''',
        f'<h1>{title}</h1>',
        f'<p>{kind}</p><p class="muted">{reset} 个起点各交换一次目标，合计 {n} 个请求、{2*n} 次物理执行。两种权限都为大脑和小脑的独立提案付费。每个请求只改变是否允许交权。</p></header>',
        '<div class="metrics">']
    for name,x in [('Direct · 仅直控',d),('Hybrid · 可委托',h)]:
        parts.append(f'<div>{name}<b>{fraction(x["strict"],n)}</b><small>严格成功率 {percent(x["strict"],n)}</small></div>')
    parts.append(f'<div>严格成功率差 · 百分点<b>{points(ci["change"],n)}</b><small>{note}</small></div></div>')
    colors = [('both_pass','均通过','#234951'),('rescue','救回','#0e8973'),('harm','破坏','#c35a32'),('both_fail','均失败','#bfcac6')]
    parts.append('<div class="trail">'+''.join(f'<span style="flex:{paid[k]};background:{col}"></span>' for k,_,col in colors if paid[k])+ '</div>')
    parts.append('<div class="key">'+''.join(f'<span><i style="background:{col}"></i>{name} {paid[k]}</span>' for k,name,col in colors)+'</div>')
    grants,changes = c['grants']['n'],c['changes']['n']
    returns = c['return_counts']
    parts.append(f'<h2>交还控制权后，任务结果改变了吗？</h2><p>{n} 个请求中授权 {grants} 次，{returns["feedback"]} 次按反馈退手，{returns["scheduled"]} 次按预定拍退手，{returns["cap"]} 次触及上限。{changes} 次实际改变命令，{fraction(c["changes"]["rescue"],changes)} 由失败变成功。交还前仍有接触：{fraction(c["contact_at_return"],grants)}。</p>')
    parts.append(start(['物理诊断','Direct','Hybrid']))
    def route(x):
        p = x['selection']
        return fraction(p['correct'],p['reported'])
    def contacted(x):
        p = x['selection']
        return fraction(p['touched_if_correct'],p['correct'])
    def converted(x):
        p = x['selection']
        return fraction(p['strict_if_correct'],p['correct'])
    for label,get in [('初始选位正确 / 已报告',route),('选对后接触目标',contacted),('选对后严格通过',converted),
                      ('第一触点只有目标',lambda x:fraction(x['first']['target'],n)),
                      ('全过程未碰到目标',lambda x:fraction(n-x['touched'],n)),
                      ('曾碰保护物',lambda x:fraction(x['protected'],n)),('末窗对齐（不区分移动对象）',lambda x:fraction(x['relation'],n)),
                      ('换成相反指令才会通过',lambda x:fraction(x['swapped'],n)),
                      ('曾严格通过但最终失守',lambda x:fraction(x['lost'],n)),
                      ('低影响通过（含严格）',lambda x:fraction(x['low_impact'],n)),
                      ('同初态双向严格通过',lambda x:fraction(x['both_roles'],reset))]:
        parts.append(td([label,get(d),get(h)]))
    parts.extend([end,'<p class="muted">不同诊断可重叠。对齐不区分移动了哪件物品；严格还要求目标接触推进、保护物不被触碰或明显移动、无过度抬升和末窗释放。低影响仅放宽至最多 2 拍保护物接触。相反指令是同一轨迹的重新判读，不是新试次。</p>'])
    parts.append('<h2>按物体组合查看结果</h2>')
    parts.append(start(['工作面 / 物体对','Direct','Hybrid','救回','破坏','去掉这组后差值 (pp)']))
    for g in c['graphs']:
        group = g['graph'].split('--')
        name = group[0]+' / '+' + '.join(NAMES[x] for x in group[1:3])
        parts.append(td([name,*(fraction(g[s],g['n']) for s in MODES),g['rescue'],g['harm'],
                         points(*g['leave_out']) if g['leave_out'] else '—']))
    parts.extend([end,'<p class="muted">区间按初态整组重采样 10,000 次，保留两种指令与两种权限。它描述这批初态的波动，不代表跨场地或全预训练分布。若没有任何翻转，退化区间不证明等效。</p>'])
    parts.append('<h2>控制墙钟与仿真时钟</h2>')
    parts.append(start(['累计秒数','仿真','控制墙钟','采集与分包','大脑往返','小脑往返','执行与记账','单次等待 P95']))
    for mode in MODES:
        t = c['modes'][mode]['timing']
        parts.append(td([mode.title(),*(f'{x/1e9:.3f}' for x in [t['sim_ns'],*(t['total_ns'][k] for k in DURATIONS[:5]),t['wait_p95_ns']])]))
    parts += [end,'<p class="muted">每次按 120 秒控制墙钟上限，仿真在等待期间暂停。单次等待为两端顺序往返之和，已含推理，不再重复相加。环境复位、模型预热和独立回放不计入控制。不是实时部署 Pace。</p>',
              '<details><summary>逐请求对照 · 按起点和角色检查</summary>',start(['起点 / 角色','目标','正确档','大脑','小脑','交还拍','更换动作','Direct','Hybrid'])]
    for r in rows:
        parts.append(td([f"{r['index']} / {r['role']}",NAMES[r['target']],slot(r['truth']),slot(r['brain']),slot(r['skill']),
                         r['hybrid']['back'] or '—','是' if r['changed'] else '否',*('通过' if r[s]['strict'] else '失败' for s in MODES)]))
    parts.extend([end,'</details><footer>只用首帧做视觉选择。交还条件并非大脑再次看图。离线报告验证收据一致性，不能独立认证权重、原图或真实采集。<br>',
                  f'计划 <code>{c["plan"]}</code><br>配对证据 <code>{c["projection"]}</code></footer></body></html>\n'])
    return ''.join(parts).encode('utf8')


def products(card,rows):
    return {'card.json':encode(card)+b'\n','requests.csv':table(rows),'report.html':html(card,rows)}


def external(path):
    def unique(items):
        doc = dict(items)
        need(len(items)==len(doc),'duplicate fields')
        return doc
    data = path.read_bytes()
    if path.suffix=='.gz':
        data = gzip.decompress(data)
    return json.loads(data,object_pairs_hook=unique)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--example',action='store_true',help='full published 369 only')
    source.add_argument('--ledger',type=Path,help='external host projection, requires both independent pins')
    source.add_argument('--register',type=int,nargs='+',metavar='INDEX',help='emit the pre-run manifest; needs --policy')
    parser.add_argument('--policy',help='precommitted sensor, authority rule and endpoints SHA-256')
    parser.add_argument('--plan')
    parser.add_argument('--seal')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--out',type=Path)
    action.add_argument('--verify',type=Path)
    opts = parser.parse_args()
    if opts.register:
        need(not any((opts.out,opts.verify,opts.plan,opts.seal)),'use --register only with --policy')
        doc = manifest(opts.register,opts.policy)
        print(encode(doc).decode())
        print('plan',pin(doc),file=sys.stderr)
        return
    need(not opts.policy,'--policy for registration only')
    if opts.example:
        need(opts.plan is None and opts.seal is None,'do not mix envelopes')
        data,original = example()
        card,rows = report(data,pin(data['plan']),pin(data),original)
    else:
        need(valid(opts.seal) and valid(opts.plan),'need independent plan and projection pins')
        card,rows = report(external(opts.ledger),opts.plan,opts.seal)
    if opts.out or opts.verify:
        outputs = products(card,rows)
        if opts.out:
            opts.out.mkdir(exist_ok=False)
            for f,b in outputs.items():
                with (opts.out/f).open('xb') as out:
                    out.write(b)
        else:
            need({p.name for p in opts.verify.iterdir()}==set(outputs),'different report files')
            for f,b in outputs.items():
                need((opts.verify/f).read_bytes().replace(b'\r\n',b'\n')==b,'changed '+f)
        print(card['projection'],pin(card),card['paired'])
    else:
        print(json.dumps(card,indent=2,sort_keys=True))


if __name__=='__main__':
    main()
