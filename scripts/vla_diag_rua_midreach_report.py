"""Render a complete independently sealed mid-reach panel without a model or simulator."""
import argparse
from collections import Counter, defaultdict
import csv
from html import escape
from io import StringIO
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from vla_diag_rua_midreach_host import (PROFILE, STUDY, card, enc, external, host, inspect, manifest, need,
                                       pin, read, roster, task)


def interval(changes):
    """Exact empirical bootstrap: draw n whole resets n times, not n*6 trials."""
    mass = Counter(changes)
    dist = {0:1}
    for _ in changes:
        next_dist = Counter()
        for v,w in dist.items():
            for delta,freq in mass.items():
                next_dist[v+delta] += w*freq
        dist = next_dist
    total = sum(dist.values())
    need(changes and total==len(changes)**len(changes),'bootstrap mass error')
    def quantile(n):
        p = 0
        for k in sorted(dist):
            p += dist[k]
            if 40*p>=total*n:
                return k
    return [quantile(1),quantile(39)]


def comparison(rows,baseline):
    changes = defaultdict(int)
    counts = {'11':0,'10':0,'01':0,'00':0}
    for r in rows:
        x,y = int(r[baseline]),int(r['strict'])
        counts[f'{x}{y}'] += 1
        changes[r['index']] += y-x
    vals = [changes[i] for i in sorted(changes)]
    return dict(retained=counts['11'],lost=counts['10'],gained=counts['01'],failed_both=counts['00'],
                net=sum(vals),reset_net=vals,interval=interval(vals))


def compile_card(rows,records,identity):
    need(len(records)==len(rows)==48 and [(r['index'],r['role'],r['event']) for r in rows]==list(roster()),
         'need a complete ordered run')
    result = card.report(rows)
    result['identity'] = identity
    result['contrasts'] = {k:comparison(rows,k) for k in ('keep','frozen')}
    detailed = []
    for r,obs in zip(rows,records,strict=True):
        job = task.generate(r['index'],r['role'])[0]
        wait = obs['tool']['wait_ns']+obs['aligned']['wait_ns']
        verdict = 'missing' if r['claim'] is None else ('correct' if r['claim']==r['aligned'] else
                  'false_positive' if r['claim'] else 'false_negative')
        detailed.append(dict(r,room=job['room'],target=job['semantic'][0],reference=job['semantic'][1],
                             verdict=verdict,opportunity=task.contrast(r['keep'],r['redirect']),
                             wall_ns=obs['wall_ns'],read_ns=sum(obs['read_ns']),tool_ns=obs['tool']['wait_ns'],
                             report_ns=obs['aligned']['wait_ns'],wait_ns=wait,rest_ns=obs['rest_ns'],
                             worker_ns=obs['tool']['ns']+obs['aligned']['ns'],replay_ns=obs['replay_ns'],
                             sim_ns=obs['motion']['sim_us']*1000,key=obs['key']))
    keys = ('wall','read','tool','report','wait','rest','worker','replay','sim')
    clock = {k:sum(r[k+'_ns'] for r in detailed) for k in keys}
    waits = sorted(r['wait_ns'] for r in detailed)
    clock.update(wall_minus_sim=clock['wall']-clock['sim'],wait_p50=waits[(len(waits)-1)//2],
                 wait_p95=waits[(95*len(waits)-1)//100])
    need(clock['wall']==clock['read']+clock['rest']+clock['wait'] and clock['worker']<=clock['wait'] and
         clock['wait']==clock['tool']+clock['report'],'incorrect budget sum')
    result.update(clock_ns=clock,episodes=len(rows),reads=3*len(rows),calls=2*len(rows),
                  total_motion_only=sum(r['physical'] for r in rows),details=pin(detailed))
    return result,detailed


def example():
    pins = read(STUDY/'closed.json')
    need(pins['plan']==PROFILE==host.lock(),'incorrect published profile')
    records = []
    for p in host.PHASES:
        doc = host.verify(p)
        need(pin(doc)==pins[p],'untrusted phase')
        records.extend(doc['records'])
    rows = inspect(records)
    stats,original = host.collect()
    need(enc(rows)==enc(original) and pin(stats)==pins['summary'],'independent count drift')
    result,details = compile_card(rows,records,dict(source='379',**pins))
    need(all(enc(result[k])==enc(stats[k]) for k in ('all','conditions','robust','requests','resets','reads','calls')),
         'published denominator drift')
    return result,details


def table(labels,rows):
    def tr(tag,row):
        return '<tr>'+''.join(f'<{tag}>{escape(str(v))}</{tag}>' for v in row)+'</tr>'
    return '<div class="scroll"><table><thead>'+tr('th',labels)+'</thead><tbody>'+''.join(
        tr('td',r) for r in rows)+'</tbody></table></div>'


def html(s,rows):
    n,a,c = s['episodes'],s['all'],s['clock_ns']
    name = 'Qwen3-VL-8B-Instruct' if s['identity']['source']=='379' else 'External supervisor'
    conditions = {'sham':'无移动','target':'只移动目标','reference':'只移动参照物'}
    def fraction(x,y):
        return f'{x}/{y}' if y else '—'
    def seconds(ns):
        return f'{ns/1e9:.3f}'
    last = a['claim_vs_last']
    def metrics(r):
        return [r['n'],r['keep'],r['redirect'],r['calls'].get('redirect',0),r['calls'].get('invalid',0),
                r['correct'],r['strict'],r['low_impact'],fraction(r['rescued'],r['eligible_rescue']),
                fraction(r['harmed'],r['eligible_harm'])]
    cond = table(['环境','格数','保持成功','改道成功','选择改道','无效','按规则选对','严格','低影响','救回 / 机会','损害 / 风险'],
                 [[label,*metrics(s['conditions'][k])] for k,label in conditions.items()]+[['全部',*metrics(a)]])
    styles = {'strict':'真实上层','keep':'固定原路线','redirect':'固定改道','frozen':'复用无移动决策','upper':'事后两选一上界'}
    coverage = table(['策略','严格 / 48','三环境全过 / 16','双向六格全过 / 8'],
                     [[label,a[k],s['robust'][k]['triples'],s['robust'][k]['sixes']] for k,label in styles.items()])
    flows = table(['对照 → 真实上层','保持','失去','新获','均败','净增','整复位 95% 区间'],
                  [[styles[k],r['retained'],r['lost'],r['gained'],r['failed_both'],r['net'],str(r['interval'])]
                   for k,r in s['contrasts'].items()])
    claims = table(['比较对象','真阳','假阳','真阴','假阴','未回答'],
                   [[label,*[a['claim_vs_'+k][col] for col in ('tp','fp','tn','fn','missing')]]
                    for k,label in [('last','被问的末拍几何'),('hold','持续 20 拍对齐'),('strict_physical','全过程严格（旁证）')]])
    costs = table(['模拟','控制墙钟','相机','选工具等待','声明等待','物理及其它','独立回放','每局等待 P50','每局等待 P95'],
                  [[seconds(c[k]) for k in ('sim','wall','read','tool','report','rest','replay','wait_p50','wait_p95')]])
    def yes(v):
        return '—' if v is None else '是' if v else '否'
    ledger = table(['复位 / 角色','目标','环境','工具','可行性','末差 mm','几何声明','末拍对齐','严格','等待 s'],
                   [[f"{r['index']} / {r['role']}",r['target'],conditions[r['condition']],r['tool'] or 'invalid',
                     r['opportunity'],f"{r['gap_um']/1000:.3f}",yes(r['claim']),yes(r['aligned']),yes(r['strict']),
                     seconds(r['wait_ns'])] for r in rows])
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'"><title>RUA · 途中反馈诊断</title>
<style>*{{box-sizing:border-box}}body{{font:16px/1.65 system-ui,'Microsoft YaHei',sans-serif;background:#faf9f5;color:#142b36;margin:auto;max-width:1140px;padding:4vw 3vw}}small,footer{{font-size:13px;color:#425e69}}header{{border-top:5px solid #07645f;padding-top:15px}}h1,h2{{line-height:1.25;text-wrap:balance}}h1{{font-size:clamp(1.8rem,4vw,3rem);margin:12px 0}}h2{{font-size:1.25rem;margin:34px 0 12px}}b{{color:#03645c}}p{{max-width:90ch}}.grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-top:18px}}.grid div{{display:flex;flex-direction:column;justify-content:space-between;background:#e3f2ed;padding:14px;border-radius:6px}}.signal{{border-left:3px solid #b16824;padding-left:12px;font-size:15px}}.grid strong{{display:block;font:600 31px/1.5 system-ui}}.scroll{{overflow:auto;margin:12px 0}}table{{border-collapse:collapse;white-space:nowrap;background:white;font-size:14px;width:100%;font-variant-numeric:tabular-nums}}td,th{{padding:9px 10px;text-align:right;border-bottom:1px solid #cedbdc}}td:first-child,th:first-child{{text-align:left}}th{{background:#153e4b;color:white}}tr:nth-child(even){{background:#f0f4f3}}code{{overflow-wrap:anywhere}}footer{{margin-top:24px}}@media(max-width:820px){{.grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}.grid div{{font-size:14px;padding:10px}}.grid strong{{font-size:25px}}td:first-child,th:first-child{{position:sticky;left:0}}td:first-child{{background:white}}tr:nth-child(even) td:first-child{{background:#f0f4f3}}}}@media print{{body{{padding:0}}table{{font-size:9px}}td,th{{padding:4px}}.scroll{{overflow:visible}}tr{{break-inside:avoid}}h2{{break-after:avoid}}}}</style>
<header><small>VLA-DIAG · RUA / MID-REACH　<span style="white-space:nowrap">{name}</span></small><h1>物体移动后，该改道吗？</h1>
<p>固定技能已向正确的物体伸手。上层比较前后两帧，选择沿原路线或向外平移 90 mm。推移结束后，它再看一帧，判断目标与参照物是否齐平。</p></header>
<section class="grid"><div>严格成功<strong>{a['strict']}/{n}</strong></div><div>同一指令三环境全过<strong>{s['robust']['strict']['triples']}/16</strong></div><div>救回 / 仅改道可过<strong>{fraction(a['rescued'],a['eligible_rescue'])}</strong></div><div>误改道 / 仅保持可过<strong>{fraction(a['harmed'],a['eligible_harm'])}</strong></div></section>
<p class="signal">上层主动改道 <strong>{a['calls'].get('redirect',0)}/{n}</strong> 次。末拍未对齐的 {n-a['aligned']} 局中，有 <strong>{last['fp']}</strong> 局被误报为已对齐。有效声明 {n-last['missing']}/{n}。</p>
<h2>01　改变路线，是否改变结果？</h2>{cond}
<p>“按规则选对”指仅在目标移动时改道，不是任务判据。救回要求原路线失败、实际改道成功；损害要求原路线成功、实际改道失败。两条路线都成功的 {a['both']} 格不算救回。工具返回无效时，实际仍走原路线，但上层不得分。</p>
<h2>02　同一指令，换一次环境还能过吗？</h2>{coverage}{flows}
<p>只有“真实上层”一行来自本次在线执行。其余各行复用两条路线的实测结果，不重新询问模型。上界不是可部署策略。净增按成功格数计，区间来自 8 个完整复位的经验重采样，不是 48 项独立技能。</p>
<h2>03　上层对终局的判断可靠吗？</h2>{claims}
<p>上层只回答末拍两物体深度差是否在 ±20 mm 内。后两行展示把该声明用于其他判据的后果，并非要求它仅凭画面报告不可见的全过程接触。独立裁判不读取声明。</p>
<h2>04　等待了多久？</h2>{costs}
<p>单位秒。前七项为总量，后两项为每局两次往返总时间的最近秩分位数。等待共 <b>{seconds(c['wait'])} s</b>，控制墙钟与模拟时钟之差为 {seconds(c['wall_minus_sim'])} s，二者不同。控制墙钟含三次采图、两次往返、物理及其它；端内耗时 {seconds(c['worker'])} s 已含在往返里。回放另列。停表物理，不能解释为实时 Pace。</p>
<h2>05　逐格核查</h2>{ledger}
<footer>两工作面 · 8 复位 · 16 条成对指令 · 48 个条件 · 96 次响应 · 144 次独立取像。上层未获真值；固定技能使用标定几何。不是自由代码代理、多项新增技能或原生 VLA 成绩。<br>卡片摘要 <code>{pin(s)}</code></footer></html>\n'''


def artifacts(s,rows):
    out = StringIO(newline='')
    writer = csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return {'report.html':html(s,rows).encode('utf8'),'card.json':enc(s)+b'\n','requests.csv':out.getvalue().encode('utf8')}


def emit(path, data, verify):
    if not verify:
        path.mkdir(exist_ok=False)
        for name,value in data.items():
            with (path/name).open('xb') as f:
                f.write(value)
    need({p.name for p in path.iterdir()}==set(data),'extra or missing files')
    for name,value in data.items():
        target = path/name
        need(not target.is_symlink() and target.read_bytes().replace(b'\r\n',b'\n')==value,'changed '+name)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--register',metavar='POLICY_SHA256')
    mode.add_argument('--example',action='store_true')
    mode.add_argument('--ledger',type=Path)
    cli.add_argument('--plan')
    cli.add_argument('--seal')
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument('--out',type=Path)
    dest.add_argument('--verify',type=Path)
    args = cli.parse_args()
    if args.ledger:
        need(args.plan and args.seal,'retain both digests independently')
        doc = read(args.ledger)
        rows = external(doc,args.plan,args.seal)
        result,details = compile_card(rows,doc['records'],dict(source='host',policy=doc['plan']['policy'],
                                                              plan=args.plan,seal=args.seal))
    else:
        need(args.plan is None and args.seal is None,'not an external ledger')
        if args.register is not None:
            need(not args.out and not args.verify,'registration prints JSON, not a report')
            p = manifest(args.register)
            sys.stdout.buffer.write(enc(p)+b'\n')
            print(pin(p),file=sys.stderr)
            return
        result,details = example()
    if args.out or args.verify:
        emit(args.out or args.verify,artifacts(result,details),args.verify is not None)
        print(pin(result))
    else:
        sys.stdout.buffer.write(enc(result)+b'\n')


if __name__=='__main__':
    main()
