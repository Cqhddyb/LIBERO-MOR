"""Descriptive summaries of validated v1 authority triads. Never substitutes proposals for runs."""
from collections import Counter, defaultdict
import csv
from html import escape
import io
from itertools import product

from vla_diag_rua_triad_card import CLOCK, COMPARISONS, MODES, SCHEMA, SIM_US, encode, need, pair_name


def reset_interval(changes):
    """Exact empirical cluster bootstrap. Each draw samples BOTH roles of a reset."""
    mass = Counter(changes)
    ways = Counter({0: 1})
    for _ in changes:
        after = Counter()
        for v, w in ways.items():
            for change, n in mass.items():
                after[v+change] += w*n
        ways = after
    count = sum(ways.values())
    need(changes and count == len(changes)**len(changes), 'bootstrap mass error')

    def quantile(n):
        cumulative = 0
        for k in sorted(ways):
            cumulative += ways[k]
            if cumulative*40 >= n*count:
                return k
    return [quantile(1), quantile(39)]


def group(rows, column):
    groups = defaultdict(list)
    for r in rows:
        groups[r[column]].append(r)
    return dict(sorted(groups.items()))


def summarize_mode(rows, mode):
    trials = [r['modes'][mode] for r in rows]
    result = {k:sum(v[k] for v in trials) for k in
              ('strict','low_impact','swapped','relation','released','safe','touched','protected','lost','ever_lost')}
    result.update(known=sum(v['matched'] is not None for v in trials),
                  matched=sum(v['matched'] is True for v in trials),
                  correct_but_failed=sum(v['matched'] is True and not v['strict'] for v in trials),
                  wrong_but_passed=sum(v['matched'] is False and v['strict'] for v in trials),
                  ever_strict=sum(v['first_strict'] is not None for v in trials),
                  low_impact_only=result['low_impact']-result['strict'],
                  recovered_after_loss=result['ever_lost']-result['lost'])
    return result


def cost(rows, mode):
    clocks = [r['modes'][mode]['clock'] for r in rows]
    total = {k:sum(c[k] for c in clocks) for k in CLOCK}
    wait = sorted(c['brain_wait']+c['skill_wait'] for c in clocks)
    sim = SIM_US * 1000 * len(rows)
    return dict(sim_ns=sim, total_ns=total, wall_minus_sim_ns=total['control']-sim, wait_ns=sum(wait),
                wait_p50_ns=wait[(len(wait)-1)//2], wait_p95_ns=wait[(95*len(wait)-1)//100])


def summarize_pair(rows, a, b, full=False):
    name = pair_name(a,b)
    pairs = [r['pairs'][name] for r in rows]
    out = {k:sum(v['transition'] == k for v in pairs) for k in ('kept','lost','gained','neither')}
    out['net'] = out['gained']-out['lost']
    for k in ('slot_pair','corrected','regressed'):
        out[k] = sum(v[k] for v in pairs)
    for k in ('writer_ticks','changed_ticks'):
        out[k] = sum(v[k] for v in pairs)
        out[k+'_positive'] = sum(v[k] > 0 for v in pairs)
    out['rescued_after_correction'] = sum(v['corrected'] and v['transition'] == 'gained' for v in pairs)
    out['harm_after_regression'] = sum(v['regressed'] and v['transition'] == 'lost' for v in pairs)
    out['failed_after_correction'] = sum(v['corrected'] and v['transition'] in ('lost','neither') for v in pairs)
    need(all(v['changed_ticks'] or v['transition'] in ('neither','kept') for v in pairs), 'unearned flip')
    if full:
        def net(block):
            return sum(r['modes'][b]['strict']-r['modes'][a]['strict'] for r in block)
        changes = [net(block) for block in group(rows,'index').values()]
        need(sum(changes) == out['net'], 'inconsistent paired outcomes')
        out['net_reset_95'] = reset_interval(changes)
        out['without_graph'] = {g:[out['net']-net(block), len(rows)-len(block)]
                                for g,block in group(rows,'graph').items()}
    return out


def portfolio(rows):
    """Three bits, in D/S/H order. A union of observations is NOT a deployable oracle."""
    cells = {''.join(bits):0 for bits in product('01', repeat=3)}
    withheld = granted_failed = no_grant_changed = 0
    for r in rows:
        d,s,h = (r['modes'][m]['strict'] for m in MODES)
        cells[f'{int(d)}{int(s)}{int(h)}'] += 1
        granted = r['modes']['hybrid']['reason'] is not None
        withheld += not d and s and not granted
        granted_failed += not d and s and granted and not h
        no_grant_changed += not granted and h != d
    need(no_grant_changed == 0 and withheld+granted_failed == cells['010'], 'unattributable selection loss')
    return dict(pattern_dsh=cells, either_full=len(rows)-cells['000']-cells['001'],
                hybrid_only=cells['001'], missed_either=cells['010']+cells['100']+cells['110'],
                skill_opportunities=cells['010']+cells['011'], skill_converted=cells['011'],
                skill_not_requested=withheld, skill_requested_but_failed=granted_failed,
                direct_only_lost=cells['100'], both_lost=cells['110'])


def block(rows, full=False):
    modes = {m:summarize_mode(rows,m) for m in MODES}
    starts = group(rows, 'index')
    paired = [v for v in starts.values() if len(v) == 2]
    for m in MODES:
        modes[m]['two_roles'] = (sum(all(r['modes'][m]['strict'] for r in v) for v in paired) if paired else None)
        if full:
            modes[m]['cost'] = cost(rows,m)
    h = [r['modes']['hybrid'] for r in rows]
    changed = [r['pairs']['direct_to_hybrid']['changed_ticks'] > 0 for r in rows]
    returns = dict(granted=sum(r['requested'] for r in rows), rise=sum(v['reason'] == 'rise' for v in h),
                   cap=sum(v['reason'] == 'cap' for v in h), returned_in_contact=sum(
                       v['contact_before_return'] is True for v in h), changed=sum(changed),
                   skill_ticks=sum(v['writer_ticks'] for v in h))
    need(returns['rise'] + returns['cap'] == returns['granted'], 'unreturned grant')
    return dict(requests=len(rows), resets=len(starts), two_role_denominator=len(paired), modes=modes,
                returns=returns, portfolio=portfolio(rows),
                pairs={pair_name(a,b):summarize_pair(rows,a,b,full) for a,b in COMPARISONS})


def report(rows, plan, seal, policy, origins):
    need(len(rows) == 32 and sorted((r['index'],r['role']) for r in rows) == list(product(range(16),range(2))),
         'need all paired resets')
    return dict(schema=SCHEMA, plan=plan, policy=policy, projection=seal, original_phases=origins,
                episodes=3*len(rows), clock='serial-two-endpoint-stop-clock-ns',
                intervals='net-count-nearest-rank-exact-whole-reset-empirical-bootstrap',
                **block(rows,True), by_surface={k:block(v) for k,v in group(rows,'surface').items()},
                by_target={k:block(v) for k,v in group(rows,'target').items()},
                by_reset={str(k):block(v) for k,v in group(rows,'index').items()})


def table(rows):
    buf = io.StringIO(newline='')
    for i, r in enumerate(rows):
        line = {k:v for k,v in r.items() if k not in ('modes','pairs')}
        for mode, v in r['modes'].items():
            line.update({mode+'_'+k:x for k,x in v.items() if k != 'clock'})
            line.update({mode+'_'+k+'_ns':v['clock'][k] for k in CLOCK})
        for pair, v in r['pairs'].items():
            line.update({pair+'_'+k:x for k,x in v.items()})
        if not i:
            writer = csv.DictWriter(buf, fieldnames=list(line), lineterminator='\n')
            writer.writeheader()
        writer.writerow({k:'NC' if x is None else x for k,x in line.items()})
    return buf.getvalue().encode('utf8')


NAMES = dict(butter='黄油', akita_black_bowl='黑碗', cream_cheese='奶油奶酪', chocolate_pudding='巧克力布丁',
             main='主桌', study='书桌', direct='大脑直控', skill='小脑单跑', hybrid='按需委托')


def grid(labels, matrix):
    def cell(tag, text):
        return '<'+tag+'>'+escape(str(text))+'</'+tag+'>'
    heads = ''.join(cell('th',label) for label in labels)
    body = ''.join('<tr>'+''.join(cell('td',x) for x in row)+'</tr>' for row in matrix)
    return '<div class="grid"><table><thead><tr>'+heads+'</tr></thead><tbody>'+body+'</tbody></table></div>'


def rate(n, total):
    return f'{n}/{total}' if total else 'NC'


def html(rows, c):
    n, starts = c['requests'], c['resets']
    data, ret, p = c['modes'], c['returns'], c['portfolio']
    sample = c['original_phases'] is not None
    title = '374 · Qwen3-VL-8B + 视觉原型' if sample else '外部宿主 · 以登记与收据为准'
    chunks = ['''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>VLA-Diag / 谁在写动作？</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f3;color:#142f34;font:15px/1.58 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1060px;margin:auto;padding:32px 24px 60px}header,footer{color:#486365;font-size:13px}header{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;border-bottom:1px solid #cad5d3;padding-bottom:13px}
header strong{letter-spacing:.09em}h1{font-size:clamp(28px,4vw,39px);line-height:1.2;margin:30px 0 10px}p{margin:8px 0 15px;color:#476466}h2{font-size:19px;margin:0 0 12px}section{margin-top:18px;padding:21px 24px;background:#fff;border:1px solid #dce4df;border-radius:14px}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:19px 0 6px}article{border-radius:13px;padding:16px 21px;background:#153e4a;color:#fff}article:nth-child(2){background:#135f57}article:last-child{background:#544777}article b{font-size:33px;margin-right:9px}article small{color:#f1f5f5}article div{margin:5px 0;background:#ffffff32;border-radius:5px;height:7px}i{display:block;background:#ffffffdc;height:100%;border-radius:5px}
.grid{overflow:auto}table{width:100%;border-collapse:collapse;text-align:right;font-size:14px;white-space:nowrap}td,th{padding:9px;border-bottom:1px solid #e1eae7}tr:last-child td{border:0}th{background:#eff5f2;color:#415f61;font-size:13px}th:first-child,td:first-child{text-align:left}td:first-child{font-weight:600}small{font-size:13px}aside{background:#ebf4ed;border-left:3px solid #277265;padding:12px 16px;margin-top:12px}p:last-child{margin-bottom:0}summary{cursor:pointer;font-weight:700}details[open] summary{margin-bottom:12px}code{overflow-wrap:anywhere}footer{margin-top:21px}footer p{margin-top:14px}
@media(max-width:700px){main{padding:18px 12px}.cards{grid-template-columns:1fr;gap:8px}section,article{padding:14px}td,th{padding:7px}}
@media print{main{padding:0}section,article{break-inside:avoid}article{color:#142f34;border:1px solid}article small{color:#142f34}details{display:none}}
</style><main>''', f'<header><strong>VLA-DIAG　/　RUA　+　HYBRID</strong><span>{title}</span></header>',
        '<h1>谁在写动作？</h1>',
        f'<p>{starts} 个复位 × 双向指令 × 3 种控制权，共 {c["episodes"]} 局。每局只拍一次前视，两个端点各自给出连续动作。以下为末窗严格成功率。</p><div class="cards">']
    for m in MODES:
        hits = data[m]['strict']
        chunks.append(f'<article>{m.title()}　{NAMES[m]}<br><b>{hits/n:.1%}</b><small>{hits} / {n} 条</small>'
                      f'<div><i style="width:{100*hits/n:.2f}%"></i></div></article>')
    chunks += ['</div><section><h2>01　从选位到完成</h2>',
               grid(['写入权','选位正确','选对未成','触及目标','碰保护物','曾达标','末尾失守','仅宽松','做成反向','双向均成'],
                    [[m.title(), rate(v['matched'],v['known']), v['correct_but_failed'] if v['known'] else 'NC',
                      v['touched'],v['protected'],v['ever_strict'],v['lost'],v['low_impact_only'],v['swapped'],
                      rate(v['two_roles'],starts)] for m,v in data.items()]),
               '<p>选位按首段实际写者统计，未报为 NC。严格要求推移、对齐、支撑、安全、无保护物接触和末 20 拍脱离；仅宽松允许安全范围内至多 2 拍保护物接触。做成反向指原轨迹满足相反任务的严格条件，不是裁判出错，不另加局数。</p></section>',
               '<section><h2>02　相同输入，改变写入权</h2>']
    pairs = []
    for a,b in COMPARISONS:
        t = c['pairs'][pair_name(a,b)]
        lo,hi = t['net_reset_95']
        pairs.append([a.title()+' → '+b.title(), t['writer_ticks_positive'], t['changed_ticks_positive'],
                      rate(t['corrected'],t['slot_pair']),t['kept'],t['gained'],t['lost'],t['neither'],
                      f'{t["net"]:+d} [{lo:+d}, {hi:+d}]'])
    chunks += [grid(['配对比较','换写者','改命令','选位纠错','保持','新获','失去','均败','净增 [95%]'], pairs),
               f'<p>按 {n} 条指令计数，95% 区间按整对复位重抽样。先换写者不一定改命令，纠正选位也不一定能完成任务。</p>',
               f'<aside>大脑未完成而小脑单跑成功的 <b>{p["skill_opportunities"]}</b> 条中，Hybrid 成功 <b>{p["skill_converted"]}</b> 条，未请求委托 {p["skill_not_requested"]} 条，已委托仍失败 {p["skill_requested_but_failed"]} 条。</aside>',
               f'<p>两条完整轨迹中至少一条成功：{p["either_full"]}。Hybrid 错失其中 {p["missed_either"]} 条，另有 {p["hybrid_only"]} 条独有成功。这是逐题实测交集与差集，不是可部署上限。</p>',
               f'<p>委托 {ret["granted"]} 次，实际相对直控改令 {ret["changed"]} 次。末端抬升归还 {ret["rise"]} 次，硬上限归还 {ret["cap"]} 次，交还前一拍仍有接触 {ret["returned_in_contact"]} 次。Skill 全程写入不算委托。</p></section>',
               '<section><h2>03　分工作面与目标</h2>']
    parts = []
    for section in ('by_surface','by_target'):
        for key, sub in c[section].items():
            q = sub['portfolio']
            parts.append([NAMES[key], sub['requests'], *(sub['modes'][m]['strict'] for m in MODES),
                          sub['returns']['granted'],q['skill_not_requested'],q['skill_requested_but_failed']])
    chunks += [grid(['切片','指令','Direct','Skill','Hybrid','委托','有机会未委托','已委托未转化¹'],parts),
               '<p>¹ 只计大脑失败、小脑单跑成功、已委托但仍失败的请求。三种写入权列均为严格成功数。工作面与目标是两种分组，不叠加。</p></section>',
               '<section><h2>04　两端等待和控制时钟</h2>']
    timing = []
    for m,v in data.items():
        cost_row = v['cost']
        clock = cost_row['total_ns']
        times = [cost_row['sim_ns'], *(clock[k] for k in CLOCK[:5]), cost_row['wait_p95_ns']]
        timing.append([m.title(), *(('<0.001' if ns < 500_000 else f'{ns/1e9:.3f}') for ns in times)])
    chunks += [grid(['秒','模拟总计','控制总计','采集','大脑往返','小脑往返','执行','单局等待 P95'],timing),
               '<p>每局 280 拍，20 Hz。等待时仿真暂停，控制墙钟限 120 秒，含采集、双端串行往返和执行，推理已在往返内。复位、预热和独立复核另计。不能当成实时部署或单模型独跑成本。</p></section>',
               '<section><details><summary>逐题核对 · 先导与两段余题均在内</summary>']
    def slot(v):
        return 'ABCD'[v] if v is not None else 'NC'
    lines = []
    for r in rows:
        v = r['modes']
        h = v['hybrid']
        lines.append([f"{r['index']} / {r['role']}", NAMES[r['target']],slot(r['truth']),slot(v['direct']['selected']),
                      slot(v['skill']['selected']), f"{h['writer_ticks']} · {h['reason']}" if h['reason'] else '—',
                      r['pairs']['direct_to_hybrid']['changed_ticks'],*('通过' if v[m]['strict'] else '失败' for m in MODES)])
    chunks += [grid(['复位 / 角色','目标','应选','大脑','小脑','交还拍','改令拍数','Direct','Skill','Hybrid'],lines),
               '</details></section><footer>这是首帧提案与反馈归还的评测，不是自由代码代理或逐拍视觉重规划。']
    if sample:
        chunks.append('大脑沿用旧版“忽略杯子”提示，但新场景旁物已更换。结果不能单独归因于模型架构。')
    chunks.append('<p>本页核对收据一致性，不能独立证明宿主真实性。<br>计划 <code>'+c['plan']+
                  '</code><br>收据 <code>'+c['projection']+'</code></p></footer></main></html>\n')
    return ''.join(chunks).encode('utf8')


def products(rows, card):
    return {'card.json':encode(card)+b'\n', 'requests.csv':table(rows), 'report.html':html(rows,card)}
