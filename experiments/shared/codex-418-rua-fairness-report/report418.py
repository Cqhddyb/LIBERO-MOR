"""Recompute the RUA evidence page from public receipts. No inference or simulation."""
import argparse
from hashlib import sha256
from html import escape
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-417-rua-surface-transfer')]
import vla_diag_rua as cli
from vla_diag_rua import canonical,digest,need,read,save,source

PINS = dict(live='fde44eba7d86b084d179bdcc56714b1172ca921f8f74b104ed11cf8f20273222',
            sensors='8040eef4a37ac1c2ae73664bc2424e34e8b178478d07fce16c39a6468359ce43',
            gain='b6c6281be46062425f56b722938ab06b36c62841834221d60058062d8a5707cb',
            transfer='58c0f4bb07eb339863507e1770cc2139b097f8bd03500c33b0a3ae53d0289fd5')
MODES = {'live':'原图 · 真实读数','gray':'灰图 · 真实读数',
         'missing':'原图 · 读数缺失','crossed':'原图 · 读数对调'}
ROOMS = ('main','kitchen','living')
LABELS = {'seen_pair':'训练配对','new_pair':'未见配对'}


def collect(archive):
    import transfer417 as study
    with cli.archive402(archive) as path:
        live = cli.live_example(path)
        sensors = cli.sensor_example(path)
        gain = cli.gain_example(path)
        cat = study.h.catalog(path)
        jobs = study.design(cat)
        need(canonical(jobs[0])==canonical(read(study.HERE/'design.json')),'changed transfer split')
        t = study.surf.combine([study.check(cat,jobs,k) for k in ('pilot','rest')])
    need(digest(t)==PINS['transfer'],'incomplete or changed transfer report')
    transfer = dict(panel='transfer',report_sha256=digest(t),certified=t['certified'],
                    outcomes=t['card'],transport=t['transport'],clock=t['clock'])
    data = dict(live=live,sensors=sensors,gain=gain,transfer=transfer)
    return data


def validate(d):
    need(digest(d)=='59ff00bc6b6df6a8e374f393f9b93a030616faed7b249b650cd38f8c8b63943a','changed diagnostic projection')
    need(d.keys()==PINS.keys() and all(v['panel']==k and v['report_sha256']==PINS[k] and
         v['certified'] is False for k,v in d.items()), 'unrecognized report or attribution')
    l,s,g,x = [d[k] for k in PINS]
    a,b = l['outcomes'],s['outcomes']
    r = b['modes']['live']
    clean,stall = a['stats']['clean'],a['stats']['stall']
    need(s['prior']==PINS['live'] and s['new_rollouts']==0 and s['online_pace'] is None and
         a['requests']==b['requests'] and a['episodes']==b['decisions']==a['requests']*2 and
         r['rescue']==stall['rescue'] and r['damage']==clean['damage'] and
         r['strict']==clean['strict']+stall['strict'] and r['paired']==a['paired_decision']['requests'] and
         set(b['modes'])==set(MODES) and all(m['evidence']==('in_loop' if k=='live' else 'branch_lookup')
         for k,m in b['modes'].items()), 'not the same live control, or a lookup mislabeled as a rollout')
    need(g['all_equal']==a['requests']==min(g['paired'].values())==max(g['paired'].values()) and
         set(g['outcomes'])=={'direct','hybrid'} and g['outcomes']['direct']['clean']==g['outcomes']['hybrid']['clean'] and
         g['outcomes']['direct']['gain']==g['outcomes']['hybrid']['gain'], 'different paths')
    c = x['outcomes']
    need(set(c['surfaces'])==set(ROOMS) and c['overall']['requests']==96 and len(c['meanings'])==8 and
         all(set(c['by_surface'][room])==set(LABELS) and all(r['requests']==16 and r['starts']==8
             for r in c['by_surface'][room].values()) for room in ROOMS), 'unmatched surface coverage')
    for pane in (l,g,x):
        need(pane['clock']=='lockstep','wrong clock')
        clocks = ([t for arm in pane['transport'].values() for t in arm.values()]
                  if pane is g else [pane['transport']])
        for t in clocks:
            need(t['wall_ns']==t['wait_ns']+t['camera_ns']+t['other_ns'] and
                 t['delegated']==t['returned']>=t['actionable']>=t['switch_to_direct'] and
                 t['reads']==t['captures']+t['hits'] and t['episodes']==t['replays'] and
                 t['sim_ns']==t['ticks']*50_000_000,'unbalanced transport or timing')


def fraction(value):
    if value is None:
        return '不适用'
    a,b = value
    need(type(a) is int and type(b) is int and 0<=a<=b and b>0,'invalid fraction')
    return f'{a}/{b}'


def bar(n,total):
    value = fraction((n,total))
    return (f'<span class="measure"><span class="track"><i style="width:{n*100/total:.3f}%"></i>'
            f'</span>{value}</span>')


def table(label,headers,rows):
    header = ''.join(f'<th scope="col">{escape(k)}</th>' for k in headers)
    body = []
    for name,*cells in rows:
        need(len(cells)+1==len(headers),'ragged row')
        body.append(f'<tr><th scope="row">{escape(name)}</th>'+''.join(f'<td>{v}</td>' for v in cells)+'</tr>')
    return (f'<div class="scroll" tabindex="0" role="region" aria-label="{escape(label)}"><table>'
            f'<thead><tr>{header}</tr></thead><tbody>'+''.join(body)+'</tbody></table></div>')


def sec(t,k):
    return f"{t[k+'_ns']/1e9:.3f}"


def title(n,name,tag):
    return f'<div class="title"><span class="num">{n:02d}</span><h2>{name}</h2><small>{tag}</small></div>'


def page(d):
    validate(d)
    live,sensors,gain,transfer = [d[k] for k in PINS]
    l = live['outcomes']
    t = live['transport']
    s = sensors['outcomes']
    g = gain['outcomes']
    x = transfer['outcomes']
    c = l['stats']['clean']
    f = l['stats']['stall']
    first = title(1,'按时交还，不等于上层救回了任务','现场闭环 · 413')
    first += '<p>第 160 拍后，Qwen3-VL-8B-Instruct 收到三帧图像和手端位移，只判断一次运动进度。判断决定接管重推还是继续委托，剩余动作预算相同。</p>'
    first += table('在环判断与实际执行',['技能状态','选择接管','严格完成','原可完成却改坏 ↓','可救回且救回 ↑'],[
        (name,r['takeover'],bar(r['strict'],r['n']),fraction(r['damage']),fraction(r['rescue']))
        for name,r in [('正常推进',c),('中途受阻',f)]])
    first += f'''<p>技能交还 <b>{t['returned']}</b> 次，下一块由上层写入 <b>{t['switch_to_direct']}</b> 次，
其中提前接管 <b>{t['early_takeover']}</b> 次。受阻后有一条在两种已测后续中都无法通过。它计入成功率的分母，但不算可救机会。</p>
<div class="clock"><strong>20 Hz 锁步</strong><span>模拟 {sec(t,'sim')} s</span><span>控制墙钟 {sec(t,'wall')} s</span>
<span>其中策略等待 {sec(t,'wait')} s</span><span>等待中模型往返 {sec(t,'model_wait')} s</span></div>'''
    second = title(2,'保留原图，只换读数，选择会变吗？','输入对照 · 415')
    second += f'''<p>同一批 {s['decisions']} 个决策点。新增 {sensors['new_calls']} 次模型判断、{sensors['new_rollouts']} 次物理执行。
只有第一行是真实在环结果；另三行用模型的实际选择查两条已执行的后续。</p>'''
    rows = []
    for k,label in MODES.items():
        r = s['modes'][k]
        rows.append((label,bar(r['correct'],s['decisions']),fraction((r['paired'],s['requests'])),
                     fraction(r['rescue']),fraction(r['damage']),'在环' if k=='live' else '查表'))
    second += table('输入对照',['当前输入','判断正确','两条件都对','救回 ↑','改坏 ↓','后果来源'],rows)
    second += f'''<aside>对调同一指令在正常与受阻时的读数后，<b>{fraction((s['follow_swapped'],s['decisions']))}</b> 次选择跟随了错误读数。
读数缺失时接管 {s['modes']['missing']['takeover']} 次。只看救回数，会把无条件接管当成好策略。</aside>'''
    third = title(3,'同一个控制器，换写入者会改变结果吗？','传输校准 · 416')
    third += '<p>这里不使用 8B 上层。固定一个只看首帧选动作的学习控制器，在第 121–160 拍将 XYZ 平移提案减半。旋转和夹爪保持不变。</p>'
    rows = []
    for arm,name in [('direct','直控'),('hybrid','分块委托')]:
        v = g[arm]
        n = v['requests']
        z = gain['transport'][arm]['gain']
        rows.append((name,fraction((v['clean']['strict'],n)),fraction((v['gain']['strict'],n)),
                     fraction((v['gain']['nominal20'],n)),f"{z['reads']} / {z['captures']}",fraction((z['replays'],n))))
    third += table('动作通道',['路径','正常严格','减半严格','减半名义末窗','RGB 请求 / 实采','回放一致'],rows)
    third += f'''<p><b>{fraction((gain['all_equal'],n))}</b> 条匹配请求的两路观测、原提案、送达动作、物理状态、接触与判决全部一致。
不是只比较总分。名义目标区也不等于物体实际对齐；同拍复用不等于已经证明提速。</p>'''
    fourth = title(4,'换到未参与拟合的工作面，还能完成吗？','组合迁移 · 417')
    fourth += '<p>同一个小控制器只在 study 工作面拟合。以下全部采用正常增益和分块委托。配对指移动物与参照物的有向组合。每个工作面均测试四种训练配对与四种未见配对。</p>'
    rows = []
    for room in ROOMS:
        for key,name in LABELS.items():
            r = x['by_surface'][room][key]
            a = r['head']
            rows.append((f'{room} · {name}',bar(r['strict'],r['requests']),fraction((r['both'],r['starts'])),
                         fraction((a['right'],r['requests'])),a['right_no_touch'],a['right_touch_failed']))
    fourth += table('分面与训练配对',['工作面 · 配对','严格完成','同起点双过','方向对','方向对但未触','方向对且触后失败'],rows)
    a = x['overall']
    def by_room(room):
        strata = x['by_surface'][room].values()
        return fraction([sum(r['head']['right'] for r in strata),sum(r['requests'] for r in strata)])
    phrase = '、'.join(f'{room} {by_room(room)}' for room in ROOMS)
    fourth += f"<p><b>严格完成 {fraction((a['strict'],a['requests']))}。</b>方向正确：{phrase}。其中 {a['head']['right_no_touch']} 条方向对却未触到目标，另有 {a['head']['right_touch_failed']} 条方向对且触到目标仍未完成。</p>"
    fourth += f'''<p>共 {a['requests']} 条请求，{a['starts']} 个起点，{len(x['meanings'])} 种操作语义。至少成功一次的语义 <b>{fraction(x['any_success'])}</b>，
三个面都至少成功一次 <b>{fraction(x['every_surface'])}</b>。方向由这个控制器的动作头核对；未获训练历史的外部模型不推定为未见。</p>
<aside>初态与成像也会随工作面改变。以上是受限控制器的诊断，不是大型 VLA、8B 上层或所有混合代理的泛化成绩，不能据此断定架构或训练的因果作用。</aside>'''
    cards = ''.join(f'<section id="s{i}">{block}</section>' for i,block in enumerate((first,second,third,fourth),1))
    anchors = ''.join(f'<li><strong>{name}</strong><code>{pin}</code></li>' for name,pin in PINS.items())
    style = (HERE/'report.css').read_text(encoding='utf8')
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none';form-action 'none'">
<title>VLA-Diag · 混合代理评测</title><style>{style}</style></head>
<body><main><header><div class="eyebrow">VLA-DIAG &nbsp; / &nbsp; HYBRID RUA <span>公开复算 · 01</span></div>
<h1>什么时候该接管？</h1><p>把判断、动作送达和物理完成分开核对。四组证据有重叠，不合并成一个分数。</p>
<div class="hero"><div><b>{fraction((c['strict']+f['strict'],l['episodes']))}</b>在环严格完成</div>
<div><b>{fraction((l['paired_completion']['requests'],l['requests']))}</b>正常与受阻都完成</div>
<div><b>{fraction(f['rescue'])}</b>受阻时救回</div><div><b>{fraction(c['damage'])}</b>正常时改坏</div></div></header>
{cards}<footer><strong>如何核验</strong> · 仓库根目录执行，Python 3.10+ 标准库，不运行模型或仿真。
<pre>python -B -I -S experiments/shared/codex-418-rua-fairness-report/report418.py --check</pre>
<details><summary>四份原生报告的 SHA-256</summary><ul>{anchors}</ul></details>
<p>锁步会等待模型，不是持续推进的部署成绩。公开摘要可以复算，不独立认证私有原件。</p></footer></main></body></html>
'''.encode('utf8')


def generate(d):
    raw = page(d)
    manifest = dict(native=PINS,summary=digest(d),reader=source(Path(__file__)),css=source(HERE/'report.css'),
                    html=sha256(raw).hexdigest(),size=len(raw))
    return raw,manifest


def check(raw,manifest):
    need((HERE/'report.html').read_bytes().replace(b'\r\n',b'\n')==raw and
         canonical(read(HERE/'manifest.json'))==canonical(manifest),'changed page, projection or source')


if __name__=='__main__':
    cli_args = argparse.ArgumentParser(description=__doc__)
    cli_args.add_argument('--pairs-zip',type=Path)
    cmd = cli_args.add_mutually_exclusive_group(required=True)
    cmd.add_argument('--build',action='store_true')
    cmd.add_argument('--check',action='store_true')
    cmd.add_argument('--out',type=Path)
    opt = cli_args.parse_args()
    raw,manifest = generate(collect(opt.pairs_zip))
    if opt.check:
        check(raw,manifest)
    else:
        with (opt.out or HERE/'report.html').open('xb') as out:
            out.write(raw)
        if opt.build:
            save(HERE/'manifest.json',manifest)
            check(raw,manifest)
    print(manifest['html'],manifest['size'])
