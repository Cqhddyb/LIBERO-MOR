"""Recount the five-arm ordered post-return experiment, not arbitrary agent logs."""
import argparse
from collections import Counter
import csv
from html import escape
from io import StringIO
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT/'experiments/shared'
HERE = SHARED/'codex-392-rua-delivery-card'
sys.path.insert(0, str(SHARED/'codex-391-rua-post-return-actuation'))
import read391 as src
from read391 import CLEAN, FAULTS, encode, need, pin, read, valid

SCHEMA = 'ordered-delivery-card-v1'
LABELS = {CLEAN:'无故障 · 伺服','first-play':'第一件 · 播放','first-servo':'第一件 · 反馈',
          'second-play':'第二件 · 播放','second-servo':'第二件 · 反馈'}


def jobs_for(actor, index, first):
    """Third-party run keys are distinct from the original internal controls."""
    need(valid(actor) and type(index) is int and index in src.PHASES.values() and
         type(first) is int and first in (0,1), 'not a registered participant or request')
    original = [j for group in src.plan()['groups'].values() for j in group if j['index'] == index and j['first'] == first]
    return [dict(j, key=pin([SCHEMA,actor,j['key']])) for j in original]


def external(filename, anchor):
    packet = read(filename)
    need(pin(packet) == anchor and set(packet) == {'actor','index','first','records'}, 'wrong external commitment')
    jobs = jobs_for(packet['actor'],packet['index'],packet['first'])
    records = packet['records']
    return src.summarize(records,jobs,src.parent()), records, dict(ledger=anchor,actor=packet['actor'])


def closed():
    docs = {name:src.verify(name) for name in src.PHASES}
    pins = {k:pin(v) for k,v in docs.items()}
    records = [row for doc in docs.values() for row in doc['records']]
    jobs = [job for group in src.plan()['groups'].values() for job in group]
    card = src.summarize(records,jobs,src.parent())
    return card, records, dict(**pins, source_card=pin(card))


def line(row, original):
    s, m, h = row['score'], original['motion'], original['host']
    i, j = row['index'], row['first']
    job = src.task.generate(i,j)[0]
    need(row['key'] == original['key'] and s['first'] == j, 'wrong score attachment')
    k = 1-j
    return dict(index=i, first=j, surface=job['room'], order='BA' if j else 'AB', arm=row['arm'],
                first_item=job['semantic'][0], second_item=job['semantic'][1], reference=job['semantic'][2],
                strict=s['strict'], low_impact=s['low_impact'], ordered=s['ordered'], premature=s['premature'],
                lost_first=s['lost_first'], nominal20=s['nominal20'], relation20=s['relation20'], released20=s['released20'],
                safe=s['safe'], first_ready=s['first_ready'], second_start=s['second_start'],
                second_ready=s['events'][k]['first_released20'], first_gap_um=s['events'][j]['final_gap_um'],
                second_gap_um=s['events'][k]['final_gap_um'], grants=len(h['grants']),
                returns=sum(x['returned'] for x in h['grants']), retired_rejections=len(h['retired']),
                contact1=row['contact_at_return'][0], contact2=row['contact_at_return'][1],
                disturbed_ticks=0 if h['fault'] is None else src.path.LENGTH, mismatched_ticks=row['changed'],
                first_proposal_delta0=row['first_request_change'], first_post_delta0=row['first_write_change_after'],
                reads=h['reads'], captures=h['captures'], hits=h['hits'], initial_rgb_diff=row['initial_rgb_differences'],
                wall_ns=h['wall_ns'], camera_ns=h['camera_ns'], sim_us=m['sim_us'],
                wall_minus_sim_ns=h['wall_ns']-1000*m['sim_us'], key=row['key'])


def contrast(triples):
    """Restoration is conditional on the clean reference; a zero denominator yields None."""
    outcomes = Counter(('both' if b else 'harmed') if a else ('rescued' if b else 'neither') for c,a,b in triples)
    eligible = sum(c and not a for c,a,b in triples)
    restored = sum(c and not a and b for c,a,b in triples)
    return dict(both=outcomes['both'], harmed=outcomes['harmed'], rescued=outcomes['rescued'],
                neither=outcomes['neither'], opportunities=eligible, restored=restored,
                fraction=[restored,eligible] if eligible else None)


def summarize(rows):
    trials = {(r['index'],r['first'],r['arm']):r for r in rows}
    requests = sorted({(r['index'],r['first']) for r in rows})
    need(len(trials) == len(rows) == 5*len(requests) > 0 and
         set(trials) == {(i,j,a) for i,j in requests for a in FAULTS}, 'incomplete or repeated comparison')
    starts = sorted({i for i,j in requests if (i,1-j) in requests})
    counts = {}
    for arm in FAULTS:
        arm_rows = [trials[i,j,arm] for i,j in requests]
        keys = ('strict','low_impact','relation20','released20','ordered','premature','lost_first','safe')
        counts[arm] = {k:sum(r[k] for r in arm_rows) for k in keys}
        counts[arm].update(both_orders=sum(all(trials[i,j,arm]['strict'] for j in (0,1)) for i in starts)
                           if starts else None)
    factors = {}
    for name in ('first','second'):
        groups = [[trials[i,j,a]['strict'] for a in (CLEAN,name+'-play',name+'-servo')] for i,j in requests]
        factors[name] = contrast(groups)
    sums = {k:sum(r[k] for r in rows) for k in ('grants','returns','retired_rejections','contact1','contact2',
            'mismatched_ticks','disturbed_ticks','reads','captures','hits','initial_rgb_diff')}
    sums.update(trials=len(rows), paired_starts=len(starts), requests=len(requests),
                impaired=sum(r['disturbed_ticks'] > 0 for r in rows),
                proposal_changes=sum(r['first_proposal_delta0'] is not None for r in rows),
                output_changes_after=sum(r['first_post_delta0'] is not None for r in rows))
    return dict(totals=sums, counts=counts, contrasts=factors)


def report(card, records, sources):
    rows = [line(x,r) for x,r in zip(card['rows'],records,strict=True)]
    results = summarize(rows)
    for key in ('returns','reads','captures','trials'):
        need(card[key] == results['totals'][key], 'accounting mismatch')
    for stage, v in results['contrasts'].items():
        need(all(v[k] == card['comparisons'][stage].get(k,0) for k in ('both','neither','rescued','harmed')),
             'outcome mismatch')
    results['totals']['matched_prefix_rgb_diff'] = sum(sum(x['pixel_differences'].values()) for x in card['contrasts'])
    traces = {}
    parent = src.parent()
    for row, raw in zip(rows, records, strict=True):
        if row['arm'] == CLEAN:
            continue
        j = row['first'] if row['arm'].startswith('first') else 1-row['first']
        gap = parent[row['index']]['screens'][0]['start']['gaps_um'][j]
        curve = [abs(gap+r[8]-r[4*j]) for r in raw['motion']['signals']]
        column = 'first_gap_um' if row['arm'].startswith('first') else 'second_gap_um'
        need(len(curve) == 560 and curve[-1] == abs(row[column]), 'error trace drift')
        traces[row['key']] = curve
    return dict(schema=SCHEMA, sources=sources, certified=False, rows=rows, absolute_gap_um=traces, **results)


def ratio(pair):
    return f"{pair[0]}/{pair[1]}" if pair else '无机会'


def chart(play, servo, tick, ymax):
    """Same scale throughout the card. A filled band denotes commanded motion suppression."""
    def x(t):
        return 43+354*t/560
    def y(um):
        return 103-90*um/ymax
    def curve(arr,color,dash):
        points = ' '.join(f'{x(t):.2f},{y(arr[t-1]):.2f}' for t in [1,*range(4,561,4)])
        return (f'<polyline points="{points}" stroke="{color}" stroke-dasharray="{dash}" '
                'stroke-width="2.4" fill="none" stroke-linejoin="round"/>')
    alt = f'执行第 {tick} 拍后干预。末态绝对进深差：播放 {play[-1]/1000:.1f}，反馈 {servo[-1]/1000:.1f} 毫米'
    return f'''<svg viewBox="0 0 410 128" role="img" aria-label="{alt}" style="display:block;width:100%;margin:8px 0 13px">
<rect x="43" y="13" width="354" height="90" fill="#f4f7f5"/>
<rect x="{x(tick):.2f}" y="13" width="{x(20)-43:.2f}" height="90" fill="#f3d4a3"/>
<path d="M43 13V103H397" fill="none" stroke="#82938e"/>
<path d="M43 {y(20000):.2f}H397" stroke="#61797c" stroke-dasharray="3 3"/>
{curve(servo,'#007467','none')}{curve(play,'#b7471c','6 4')}
<g fill="#506469" font-size="12" text-anchor="end"><text x="38" y="17">{ymax//1000}</text>
<text x="38" y="{y(20000)+4:.2f}">20</text><text x="38" y="107">0</text></g>
<g fill="#506469" font-size="12" text-anchor="middle"><text x="44" y="120">1</text>
<text x="{x(tick):.2f}" y="120">{tick}</text><text x="390" y="120">560</text></g></svg>'''


def render(c):
    t, f = c['totals'], c['contrasts']
    n = t['requests']
    count = c['counts']
    title = '交还后，动作真的执行了吗？'
    sub = '特权固定控制 · 两个已知可行起点' if 'source_card' in c['sources'] else '外部五臂账本 · 一条请求'
    def metric(label,num,unit):
        return f'<div class="stat"><span>{label}</span><strong>{num}</strong><small>{unit}</small></div>'
    metrics = ''.join([metric('授权如期交还',f"{t['returns']}/{t['grants']}",'次 · 与任务成败分开'),
                       metric('下游改写',t['mismatched_ticks'],'拍 · 夹爪保持原值'),
                       metric('第一件恢复',ratio(f['first']['fraction']),'原可行、播放失败时'),
                       metric('第二件恢复',ratio(f['second']['fraction']),'原可行、播放失败时')])
    def row(a):
        v = count[a]
        b = v['both_orders']
        both = '—' if b is None else f"{b}/{t['paired_starts']}"
        stats = ''.join(f'<td>{v[k]}/{n}</td>' for k in ('relation20','released20','ordered','lost_first','low_impact'))
        return (f'<tr><th>{LABELS[a]}</th>{stats}<td class="number">{v["strict"]}/{n}</td>'
                f'<td>{both}</td></tr>')
    def cell(a):
        label = '严格通过' if a['strict'] else '末窗未通过' if not a['released20'] else '路径未通过'
        ok = 'ok' if a['strict'] else 'bad'
        return (f'<span class="{ok}">{label}</span>'
                f'<small>末态深度差 {a["first_gap_um"]/1000:+.1f} / {a["second_gap_um"]/1000:+.1f} mm</small>')
    requests = sorted({(r['index'], r['first']) for r in c['rows']})
    traces = c['absolute_gap_um']
    ymax = max(120000,((max(max(s) for s in traces.values())+19999)//20000)*20000)
    panels = []
    for i,j in requests:
        by_arm = {r['arm']:r for r in c['rows'] if r['index'] == i and r['first'] == j}
        r = by_arm[CLEAN]
        text = ' → '.join(src.task.atlas.label(r[k]) for k in ('first_item','second_item'))
        lines = []
        for stage, tick in [('first',140), ('second',420)]:
            a,b = [by_arm[stage+'-'+s] for s in ('play','servo')]
            lines.append(f'<div class="stage"><b>交还 {tick}</b><div>播放 · {cell(a)}</div><div>反馈 · {cell(b)}</div></div>')
            lines.append(chart(traces[a['key']],traces[b['key']],tick,ymax))
        panels.append(f'<article><small>{r["surface"].upper()} · 起点 {i} / {r["order"]}</small>'
                      f'<h3>{escape(text)}</h3>{"".join(lines)}</article>')
    query = ' · '.join(f'{key}: {s[:12]}' for key,s in c['sources'].items())
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f5ef;color:#172e32;font:16px/1.6 "Microsoft YaHei",system-ui,sans-serif}}main{{max-width:1150px;margin:auto;padding:38px 5%}}
header{{border-top:4px solid #106259;padding-top:16px}}h1{{font-size:clamp(1.8rem,4vw,2.65rem);margin:.2em 0;font-weight:750;line-height:1.28}}h2{{margin:30px 0 10px;font-size:1.25rem}}h3{{margin:5px 0 14px;font-size:1.1rem}}p{{margin:10px 0}}small,.meta{{color:#506469;font-size:.85rem;display:block}}.meta{{letter-spacing:.06em;font-weight:700}}
.stats,.cases{{display:grid;gap:12px;grid-template-columns:repeat(4,minmax(0,1fr));margin-top:20px}}.stat,article,.scroller{{background:#fff;border:1px solid #d4dfda;border-radius:10px;padding:16px}}strong{{font-weight:750;display:block;line-height:1.5;font-size:2rem;color:#0a6255}}.stat:nth-child(2) strong,.bad{{color:#ac471b}}.ok,.number{{color:#066152;font-weight:700}}.scroller{{padding:0;overflow-x:auto}}table{{border-collapse:collapse;width:100%;white-space:nowrap;text-align:right;font-variant-numeric:tabular-nums}}th,td{{padding:11px 14px;border-bottom:1px solid #e4ebe7}}th:first-child{{text-align:left}}thead{{background:#143f40;color:white}}tbody tr:last-child>*{{border:none}}.cases{{grid-template-columns:1fr 1fr}}.stage{{display:grid;grid-template-columns:auto 1fr 1fr;gap:10px;border-top:1px solid #e4ebe7;padding-top:10px;margin-top:10px;font-size:.9rem}}.stage small{{font-size:.78rem}}footer{{margin:26px 0;overflow-wrap:anywhere}}a{{color:#085852}}
@media(max-width:900px){{.stats{{grid-template-columns:1fr 1fr}}.cases{{grid-template-columns:1fr}}}}@media(max-width:540px){{main{{padding:20px 4%}}.stat{{padding:11px}}.stage{{grid-template-columns:1fr 1fr}}.stage b{{grid-column:span 2}}small,.meta{{font-size:.8rem}}.stats{{gap:8px}}body{{font-size:15px}}}}
</style><main><header><div class="meta">VLA-DIAG / RUA &nbsp;·&nbsp; {sub}</div><h1>{title}</h1>
<p>直控先后接手两次。一次接手后，执行端把连续 20 拍的运动指令置零，夹爪不变，物理时间照走。比较继续播放原动作与依据实际手部位姿重新计算。</p></header>
<div class="stats">{metrics}</div><h2>相同的 {n} 条请求，每条比较五种条件</h2>
<div class="scroller"><table><thead><tr><th>条件</th><th>终点齐平</th><th>放手末窗</th><th>顺序正确</th><th>首件失守</th><th>低影响</th><th>严格</th><th>双向严格</th></tr></thead>
<tbody>{''.join(row(a) for a in FAULTS)}</tbody></table></div>
<p><small>终点、放手各看最后 20 拍；严格还要求按序推移、保持第一件、保护参照物。首件失守越少越好。窄屏可左右滑表。双向严格的分母是起点，并非试次数。</small></p>
<p><b>第一件还没有放手稳住，就开始了第二件：</b>第一件受扰后继续播放为 {count['first-play']['premature']}/{n}，第二件受扰后继续播放为 {count['second-play']['premature']}/{n}。反馈伺服分别为 {count['first-servo']['premature']}/{n}、{count['second-servo']['premature']}/{n}。</p>
<h2>交还和执行分别核对</h2>
<p>{t['trials']} 条物理记录，每条 560 拍（28 秒模拟时间）。旧权限写入被拒 {t['retired_rejections']} 次。交还当拍仍接触指定物体：第一件 {t['contact1']}/{t['trials']}，第二件 {t['contact2']}/{t['trials']}。{t['reads']} 次读图、{t['captures']} 次渲染。反馈相对原件出现新提案 {t['proposal_changes']} 条，干预结束后实写不同 {t['output_changes_after']} 条。改令不等于救回。</p>
<h2>交还后，两条轨迹在哪里分开？</h2>
<p><b style="color:#b7471c">┄ 播放原动作</b>　<b style="color:#007467">━ 反馈伺服</b>　<span style="background:#f3d4a3">运动置零 20 拍</span></p>
<small>横轴是物理拍数，纵轴是本次受扰物体与参照物的绝对进深差（毫米）。灰虚线为 20 mm，仅表示深度条件。曲线显示首拍及每 4 拍的实测值；末态数值按两件操作的先后顺序列出。</small>
<div class="cases">{''.join(panels)}</div>
<footer><p>交还编号按已执行拍数。深度差按先后两件列出，正值表示相对参照物更靠近底座。反馈使用已知路径与实际 TCP，不读取图片。该对照不评估自主委托、学习模型或实时部署，不认证外部自报证据。</p>
<a href="requests.csv">逐条数据 CSV</a>　<a href="card.json">完整统计 JSON</a><small>{escape(query)}</small></footer></main></html>'''


def files(data):
    out = StringIO()
    w = csv.DictWriter(out,fieldnames=list(data['rows'][0]),lineterminator='\n')
    w.writeheader()
    w.writerows(data['rows'])
    return {'requests.csv':out.getvalue().encode('ascii'), 'card.json':encode(data)+b'\n',
            'report.html':(render(data)+'\n').encode('utf8')}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--example',action='store_true')
    mode.add_argument('--ledger',type=Path)
    cli.add_argument('--seal')
    output = cli.add_mutually_exclusive_group(required=True)
    output.add_argument('--out',type=Path)
    output.add_argument('--verify',type=Path)
    args = cli.parse_args()
    if args.example:
        need(not args.seal, 'example has its own seals')
        data = report(*closed())
        need(read(HERE/'closed.json') == dict(sources=data['sources'],card=pin(data)), 'changed example')
    else:
        need(valid(args.seal), 'need independent external ledger commitment')
        data = report(*external(args.ledger,args.seal))
    parts = files(data)
    if args.out:
        args.out.mkdir(exist_ok=False)
        for name, content in parts.items():
            with (args.out/name).open('xb') as f:
                f.write(content)
    else:
        need({p.name for p in args.verify.iterdir()} == set(parts) and all(
             (args.verify/name).read_bytes().replace(b'\r\n',b'\n') == content for name,content in parts.items()),
             'bad report files')
    print(pin(data),data['totals'],data['contrasts'])


if __name__ == '__main__':
    main()
