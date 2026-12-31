"""Compare independent 403 Direct / Hybrid receipts. No simulator, model or archive execution."""
import argparse
from collections import Counter
import csv
from html import escape
from io import StringIO
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import vla_diag_pair_host as host
from vla_diag_pair_host import canonical, digest, need, read, pairs

ARMS = ('direct','hybrid')
LABEL = {'mover':'改变移动物','reference':'改变参照物','order':'改变先后顺序'}
OUTCOMES = {'kept':'两路通过','gain':'仅委托组通过','loss':'仅直控通过','neither':'两路未过'}


def differences(x,y,u,v):
    """Times are not inferred from per-rollout hashes. Blocks and post-step frames are 1-based."""
    def first(a,b,key):
        return next((n for n,(left,right) in enumerate(zip(a,b,strict=True),1) if key(left)!=key(right)),None)
    a,b = x['blocks'],y['blocks']
    need(len(a)==len(b) and len(u)==len(v),'unmatched budgets')
    obs = first(a,b,lambda r:r['packet'])
    act = first(a,b,lambda r:r['applied'])
    need((act is None)==(x['commands']==y['commands']),'block and whole-tape commitments disagree')
    # Within a block the observation is collected before either actor can write.
    cause = ('input_first' if obs and (act is None or obs<=act) else 'action_first' if act else 'same_io')
    return dict(first_input_block=obs,first_action_block=act,io_order=cause,
                first_contact_tick=first(u,v,lambda r:r[12:14]),first_signal_tick=first(u,v,lambda r:r),
                identical_states=x['states']==y['states'],identical_raw=x['raw']==y['raw'])


def grade(cat,package,is_direct):
    plan,pin,evidence,seal = package
    report = host.verify(cat,plan,pin,evidence,seal)['report']
    need((plan['actor']['skill'] is None)==is_direct,'wrong control permission')
    return report['rows'],evidence['ledger']['records'],evidence['traces']


def outcome(both):
    return ('neither','gain','loss','kept')[2*int(both[0])+int(both[1])]


def compare(cat,groups):
    """Each group is a Direct and a Hybrid (plan, pin, evidence, seal) quadruple."""
    starts = {s['id']:s for s in cat['starts']}
    used,commitments,rows,identities = set(),[],[],{}
    meters = {}
    for direct,hybrid in groups:
        left,right = direct[0],hybrid[0]
        need(left['ids']==right['ids'] and not used.intersection(left['ids']) and
             left['actor']['chunk']==right['actor']['chunk'],'unpaired, duplicate, or unequal horizon')
        used.update(left['ids'])
        inputs = dict(zip(ARMS,(direct,hybrid),strict=True))
        commitments.append({k:dict(plan=x[1],seal=x[3]) for k,x in inputs.items()})
        for k,x in inputs.items():
            identity = digest(x[0]['actor'])
            need(identities.setdefault(k,identity)==identity,'participants changed across batches')
        a,b = grade(cat,direct,True),grade(cat,hybrid,False)
        for first,second in zip(zip(*a,strict=True),zip(*b,strict=True),strict=True):
            x,y = first[0],second[0]
            need(all(x[k]==y[k] for k in ('pair','axis','side')) and x['key']!=y['key'],'incorrect task or key')
            s = starts[x['pair']]
            side = x['side']
            meta,_ = pairs.TASKS[s['code']].generate(s['index'],side)
            row = dict(pair=s['id'],axis=s['axis'],side=side,instruction=meta['instruction'],
                       change=outcome([r['assigned']['strict'] for r in (x,y)]))
            row.update(differences(first[2],second[2],first[1]['signals'],second[1]['signals']))
            same = row['io_order']=='same_io' and row['identical_states'] and row['identical_raw'] and row['first_signal_tick'] is None
            row['matched_path'] = same
            for arm,(r,rec,trace) in zip(ARMS,(first,second),strict=True):
                assigned = r['assigned']
                counts = meters.setdefault((s['axis'],arm),Counter())
                counts.update(host.audit(s,inputs[arm][0]['actor'],rec,trace))
                counts.update({k:int(assigned[k]) for k in ('strict','low_impact','relation20','released20')})
                reverse = r['swapped_read_only']['strict']
                lost = assigned['lost_first'] if s['axis']=='order' else assigned['lost_at_end']
                contacts = sum(bool(rec['signals'][g['end']-1][12]) for g in trace['grants'])
                counts.update(opposite=int(reverse),lost=int(lost),returns_touching=contacts)
                row.update({arm+'_'+k:v for k,v in dict(strict=assigned['strict'],low_impact=assigned['low_impact'],
                    released20=assigned['released20'],reverse=reverse,lost=lost,returns=len(trace['grants']),
                    returns_touching=contacts,wait_ns=r['wait_ns'],wall_ns=r['wall_ns'],sim_ns=r['sim_ns']).items()})
            rows.append(row)
    need(rows,'no completed pairs')
    rows.sort(key=lambda r:(r['pair'],r['side']))
    axes = {}
    for axis in sorted({r['axis'] for r in rows}):
        sub = [r for r in rows if r['axis']==axis]
        n = len(sub)//2
        need(n*2==len(sub) and all(a['pair']==b['pair'] and (a['side'],b['side'])==(0,1)
             for a,b in zip(sub[::2],sub[1::2],strict=True)), 'one side missing')
        both = {arm:sum(a[arm+'_strict'] and b[arm+'_strict'] for a,b in zip(sub[::2],sub[1::2],strict=True))
                for arm in ARMS}
        axes[axis] = dict(starts=n,requests=len(sub),both=both,matched=sum(r['matched_path'] for r in sub),
                          io_order=dict(Counter(r['io_order'] for r in sub)),
                          unchanged_verdict_different_path=sum(not r['matched_path'] and r['change'] in ('kept','neither') for r in sub),
                          change={k:sum(r['change']==k for r in sub) for k in OUTCOMES},
                          **{arm:dict(meters[axis,arm]) for arm in ARMS})
    inventory = pairs.inventory(pairs.select(cat,sorted(used)))
    return dict(schema='atlas-matched-control-paths-v1', actors=identities, sources=commitments,
                subset=len(used)!=len(starts),certified=False,inventory=inventory,axes=axes,rows=rows)


def html(card):
    inv = card['inventory']
    sections = []
    for axis,m in card['axes'].items():
        n = m['requests']
        def pair(field,denominator=None):
            return ''.join(f'<td>{m[k][field]}{f" / {denominator}" if denominator else ""}</td>' for k in ARMS)
        table = ''.join(f'<tr><th>{label}</th>{pair(field,n)}</tr>' for field,label in (
            ('strict','严格完成'),('low_impact','低影响通过（含严格）'),('opposite','只符合反向指令'),
            ('released20','末窗释放并保持'),('lost','首件完成后失守' if axis=='order' else '曾严格通过但末拍失守')))
        table += '<tr><th>同一起点两题都通过</th>'+''.join(f'<td>{m["both"][k]} / {m["starts"]}</td>' for k in ARMS)+'</tr>'
        table += ''.join(f'<tr><th>{label}</th>{pair(key)}</tr>' for key,label in (
            ('returned','交还次数'),('returns_touching','交还时仍有机器人接触'),('actionable','交还时仍有预算'),
            ('reads','RGB 读取'),('captures','实际 RGB 采样'),('replays','无图回放通过')))
        clocks = []
        colors = ['#036267','#249e86','#c3893d','#bccacc']
        for arm in ARMS:
            z = m[arm]
            bar,legend = [],[]
            for field,label,color in zip(('upper_ns','skill_ns','camera_ns','other_ns'),
                                         ('上层等待','技能等待','相机','其余控制'),colors,strict=True):
                v = z[field]
                bar.append(f'<i style="background:{color};width:{v/z["wall_ns"]*100:.6f}%"></i>')
                legend.append(f'<span style="border-color:{color}">{label} {v*1e-9:.3f}s</span>')
            clocks.append(f'<p><b>{arm.title()}</b> · 墙钟 {z["wall_ns"]*1e-9:.3f}s · 模拟 {z["sim_ns"]*1e-9:.2f}s</p>'
                          f'<div class="bar">{"".join(bar)}</div><div class="legend">{"".join(legend)}</div>')
        deltas = ''.join(f'<div><em>{v}</em><b>{m["change"][k]}</b></div>' for k,v in OUTCOMES.items())
        sections.append(f'''<section><h2>{LABEL[axis]} <small>{m['starts']} 对 · 每路 {n} 条</small></h2>
<div class="counts">{deltas}</div>
<p>输入、实写动作、物理状态、原始物体与接触记录、逐拍信号全部相同：<b>{m['matched']} / {n}</b>。
严格判分相同但路径不同：<b>{m['unchanged_verdict_different_path']}</b>。</p>
<div class="grid"><table><thead><tr><th>过程与结果</th><td>Direct</td><td>Hybrid</td></tr></thead>
<tbody>{table}</tbody></table><div><h3>时间花在哪里？</h3>{''.join(clocks)}
<p class="note">每条色带为该组控制墙钟的构成。等待按实际阻塞计费，不是墙钟减模拟时间。两组调用负载不同，不能据此计算速度收益。</p></div></div></section>''')
    entries = []
    for r in card['rows']:
        diag = [r[k] or '—' for k in ('first_input_block','first_action_block','first_contact_tick','first_signal_tick')]
        entries.append(f'''<tr><th>{escape(r['pair'])} · {r['side']+1}<details><summary>指令</summary>{escape(r['instruction'])}</details></th>
<td>{OUTCOMES[r['change']]}</td>{''.join(f'<td>{v}</td>' for v in diag)}<td>{'一致' if r['matched_path'] else '不同'}</td></tr>''')
    scope = '子集' if card['subset'] else '全量'
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>同题两路 · VLA-Diag</title><style>
*{{box-sizing:border-box}}body{{max-width:1120px;margin:36px auto;padding:0 24px;color:#163137;background:#f5f8f6;font:15px/1.6 system-ui,sans-serif;font-variant-numeric:tabular-nums}}
header{{padding:24px;background:#113d41;color:white;border-radius:12px}}h1,h2,h3,p{{margin:8px 0 14px}}header small{{letter-spacing:2px;color:#90dfc7}}h2 small{{color:#557373;font-size:14px;font-weight:400}}
section{{margin:18px 0;border:1px solid #dce6e0;background:white;border-radius:12px;padding:20px}}.grid{{display:grid;grid-template-columns:1.1fr 1fr;gap:28px}}.counts{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}}.counts div{{background:#eff6f3;padding:10px 14px;border-radius:8px}}.counts b{{font-size:26px;display:block}}em{{font-style:normal;font-size:13px}}.bar{{border-radius:5px;overflow:hidden;display:flex;height:14px}}.legend{{display:flex;gap:8px 12px;flex-wrap:wrap;margin:12px 0 24px;font-size:13px}}span{{border-left:4px solid;padding-left:6px}}.note,footer,summary{{font-size:13px;color:#4b696c}}summary{{cursor:pointer}}.wide{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:6px 8px;text-align:right;font-weight:400;border-bottom:1px solid #e5edea}}th{{text-align:left}}thead{{background:#e2efeb}}thead td,thead th{{font-weight:600}}details{{max-width:330px}}footer{{overflow-wrap:anywhere}}a{{color:#036267}}@media(max-width:780px){{body{{padding:0 10px}}.grid{{grid-template-columns:1fr}}.counts{{grid-template-columns:1fr 1fr}}section{{padding:12px}}}}
</style><header><small>VLA-DIAG &nbsp; / &nbsp; PAIRED CONTROL</small><h1>同一条指令，换控制权后哪里变了？</h1>
{scope} · {inv['starts']} 对起点 · {inv['requests']} 条不同请求 · {inv['meanings']} 种操作语义 · 每条请求两次独立执行</header>
{''.join(sections)}<section><h2>逐条检查首次差异</h2><p class="note">序号从 1 开始。输入在写入前采集，动作只定位到块；接触比较机器人和指尖位图，信号比较全部 16 个整数。— 表示该列未检出差异。状态和原始接触摘要只有整局粒度。</p>
<div class="wide"><table><thead><tr><th>起点 · 指令</th><td>严格结果</td><td>输入块</td><td>动作块</td><td>接触拍</td><td>信号拍</td><td>全路径</td></tr></thead><tbody>{''.join(entries)}</tbody></table></div></section>
<footer>独立重判，不认证自签执行。委托组有技能调用权限，不等于每条都调用。按需调用协议不隔离权重、配置或委托决策的因果效应。<br>
<a href="requests.csv">逐条 CSV</a> · <a href="card.json">完整 JSON</a> · 规范摘要 {digest(card)}</footer></html>'''


def outputs(card):
    buf = StringIO(newline='')
    writer = csv.DictWriter(buf,fieldnames=sorted(card['rows'][0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(card['rows'])
    return {name:(text.rstrip('\n')+'\n').encode('utf8') for name,text in (
        ('card.json',canonical(card)),('report.html',html(card)),('requests.csv',buf.getvalue()))}


def emit(card,dest,verify):
    data = outputs(card)
    if verify:
        need({p.name for p in dest.iterdir()}==set(data) and all((dest/n).read_bytes().replace(b'\r\n',b'\n')==v
             for n,v in data.items()),'changed published result')
    else:
        dest.mkdir(exist_ok=False)
        for name,value in data.items():
            with (dest/name).open('xb') as out:
                out.write(value)
    print(digest(card),card['inventory']['requests'],'unique requests')


def external(args):
    plan,pin,evidence,seal = args
    return read(Path(plan)),pin,read(Path(evidence)),seal


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    for key in ARMS:
        cli.add_argument('--'+key,nargs=4,action='append',metavar=('PLAN','PIN','EVIDENCE','SEAL'))
    out = cli.add_mutually_exclusive_group(required=True)
    out.add_argument('--out',type=Path)
    out.add_argument('--verify',type=Path)
    opt = cli.parse_args()
    cat = host.catalog(opt.archive)
    need(opt.direct and opt.hybrid,'provide both paths')
    batches = [(external(a),external(b)) for a,b in zip(opt.direct,opt.hybrid,strict=True)]
    emit(compare(cat,batches),opt.out or opt.verify,opt.verify is not None)
