"""Generate verifiable intention cards from complete, independently sealed paired records."""
import argparse
import csv
from html import escape
from io import StringIO
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_intent_host as sdk
from vla_diag_rua_intent_host import enc, need, old, panel, pin, read, roster, task
from vla_diag_rua_midreach_report import emit, table


def compile_card(identity,entries,records,scores):
    """No authority is derived from user-entered scores. Call external() or example()."""
    rows = []
    for x,r in zip(entries,records,strict=True):
        mode,i,h,event,j = x['case']
        turn = r['turn']
        job = old.task.generate(i,j)[0]
        target,other = job['semantic']
        moved = None if event=='sham' else job['items'][task.EVENTS.index(event)-1]
        expected = 'redirect' if moved==target else 'keep'
        rows.append(dict(access=mode,reset=i,arm=h,event=event,intent=j,room=job['room'],
                         arm_matches=h==j,target=target,reference=other,moved=moved,expected=expected,
                         tool=turn['value'],correct=turn['value']==expected,wait_ns=turn['wait_ns'],
                         worker_ns=turn['ns'],source=x['source'],key=r['key']))
    indexed = {(r['access'],r['reset'],r['arm'],r['event'],r['intent']):r for r in rows}
    need(len(indexed)==len(rows)==192 and len({r['source'] for r in rows})==48,'missing panel')
    timing = {}
    for a in task.ACCESS:
        part = [r for r in rows if r['access']==a]
        waits = sorted(r['wait_ns'] for r in part)
        n = len(part)
        timing[a] = dict(worker=sum(r['worker_ns'] for r in part),roundtrip=sum(waits),
                         p50=waits[(n-1)//2],p95=waits[(n*95-1)//100])
        need(n==96 and sum(r['correct'] for r in part)==scores[a]['questions']['passed'] and
             sum(r['correct'] and indexed[a,r['reset'],r['arm'],r['event'],1]['correct'] for r in part
                 if not r['intent'] and r['moved'])==scores[a]['changed_pairs']['both_correct'],
             'independent per-object and per-role answers disagree')
    return dict(identity=identity,panel=sdk.SOURCE,results=scores,timing_ns=timing,
                questions=len(rows),image_pairs=48,details=pin(rows)),rows


def external(doc,digest,seal):
    scores = sdk.validate(doc,digest,seal)
    identity = dict(source='participant',registration=digest,seal=seal,policy=doc['plan']['policy'])
    return compile_card(identity,roster(),doc['records'],scores)


def render(card,rows):
    modes = {'visual':'仅图像与指令','sensor':'另给移动物体名称'}
    title = 'Policy ' + escape(card['identity']['policy'][:12])
    results = card['results']
    def fmt(m):
        return str(m['passed'])+'/'+str(m['n'])
    def badge(a):
        r = results[a]
        return (f'<div class="{a}">{modes[a]}<strong>{r["changed_pairs"]["both_correct"]}<small> / 32 对</small></strong>'
                f'逐问正确 {fmt(r["questions"])} · 静止双问均对 {fmt(r["static_pairs"])}</div>')
    flow = results['visual_to_sensor']['changed_pairs']
    changes = table(['输入条件','双问都对','两问相反且都错','都保持','都改道','存在无效答复'],
                    [[modes[a],*[results[a]['changed_pairs'][k] for k in
                                 ('both_correct','reversed','both_keep','both_redirect','invalid')]] for a in task.ACCESS])
    scope = table(['输入条件','手与意图相符','手与意图不同','三环境全对','双意图六问全对','整组十二问全对'],
                  [[modes[a],*[fmt(results[a][k]) for k in
                               ('arm_matches','arm_differs','by_intent','both_intents','both_reaches')]] for a in task.ACCESS])
    tools = table(['输入条件','移动目标时改道 /32','仅参照移动时改道 /32','未移动时改道 /32','无效答复 /96'],
                  [[modes[a],*[results[a]['options'][c]['redirect'] for c in ('target','reference','sham')],
                    sum(x['invalid'] for x in results[a]['options'].values())] for a in task.ACCESS])
    clocks = table(['输入条件','总往返','其中工作端','单问 P50','单问 P95'],
                   [[modes[a],*[f'{card["timing_ns"][a][k]/1e9:.3f}' for k in
                                ('roundtrip','worker','p50','p95')]] for a in task.ACCESS])
    by = {(r['access'],r['reset'],r['arm'],r['event'],r['intent']):r for r in rows}
    def cell(mode,i,h,e):
        pair = [by[mode,i,h,e,j] for j in (0,1)]
        code = ' / '.join({'keep':'保','redirect':'改',None:'缺'}[r['tool']] for r in pair)
        mark = 'passed' if all(r['correct'] for r in pair) else 'missed'
        return f'<td class="{mark}">{code} {"✓" if mark=="passed" else "×"}</td>'
    blocks = []
    for i in panel.INDICES:
        objects = [old.task.scene.atlas.label(n) for n in old.task.generate(i,0)[0]['items'][:2]]
        for h in (0,1):
            cells = ''.join(cell(a,i,h,e) for a in task.ACCESS for e in task.EVENTS)
            blocks.append(f'<tr><td>{i} · {escape(objects[0])} / {escape(objects[1])}</td><td>{"AB"[h]}</td>{cells}</tr>')
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>RUA · 同图换指令</title><style>
*{{box-sizing:border-box}}body{{margin:auto;max-width:1120px;padding:3.5vw 4vw;color:#193443;background:#fbfaf6;font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif}}header{{border-top:5px solid #13675c;padding-top:1em}}
small,footer{{color:#486572;font-size:14px}}h1,h2,strong{{line-height:1.25}}h1{{font-size:clamp(26px,3.5vw,42px);margin:12px 0}}h2{{margin:30px 0 12px;font-size:21px}}p{{max-width:92ch}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}.grid div{{padding:16px 20px;border-radius:6px;font-size:15px}}strong{{display:block;font-size:42px;margin:6px 0}}.visual,.passed{{background:#dcefe8;color:#075c51}}.sensor{{background:#e6edf6;color:#274c70}}.missed{{background:#f8ece3;color:#8d421f}}
.scroll{{overflow:auto;margin:12px 0}}table{{border-collapse:collapse;white-space:nowrap;background:white;font-size:14px;width:100%;font-variant-numeric:tabular-nums}}td,th{{padding:9px 11px;text-align:right;border-bottom:1px solid #cadbd9}}td:first-child,th:first-child{{text-align:left}}th{{background:#153e4b;color:white}}tr:nth-child(even) td:not([class]){{background:#f0f4f3}}td.passed,td.missed{{text-align:center}}code{{overflow-wrap:anywhere}}footer{{margin-top:20px}}
@media(max-width:740px){{.grid{{grid-template-columns:1fr}}.grid div{{font-size:14px;padding:12px}}strong{{font-size:32px}}}}@media print{{body{{padding:0}}.scroll{{overflow:visible}}table{{font-size:9px}}td,th{{padding:4px}}tr{{break-inside:avoid}}h2{{break-after:avoid}}}}</style>
<header><small>VLA-DIAG · RUA / SAME VIEW　{title}</small><h1>画面一样，换指令会换路线吗？</h1>
<p>同一对前后图，分别问推 A 和推 B。若 A 被移动，第一问应改道，第二问应保持。若没有物体移动，两问都应保持。手可能正向别的目标伸去。</p></header>
<h2>移动后，两条相反指令都答对</h2><section class="grid">{badge('visual')}{badge('sensor')}</section>
<p>额外信息来自已知移动记录，属于特权诊断，不计入普通视觉成绩。加入这条信息后，32 对中有 <b>{flow['gained']} 对由错变对</b>，{flow['lost']} 对从通过变为未通过，{flow['retained']} 对一直通过，{flow['neither']} 对都没通过。</p>
<h2>01　错在没有切换，还是切换方向反了？</h2>{changes}{tools}
<p>同图两问的菜单、跟踪器事实和图像字节不变。忽略指令的无记忆确定性程序单问至多 64/96，且不能同时答对任一移动双问。格式不合法计错，不补答。</p>
<h2>02　手的方向与指令不一致时</h2>{scope}
<p>每个复位有两种伸手方向。每个方向有两条指令，各问没有移动、移动 A、移动 B 三种情形。十二问共用一个复位，不是十二项独立技能。</p>
<h2>03　逐对核查</h2><p>左、右分别是请求推 A、推 B 时的回答。保 = 保持，改 = 改道，缺 = 无效。✓ 要求两问都对。A、B 指表中从左到右的两个物体，未作为编号提示给模型。</p>
<div class="scroll"><table><thead><tr><th>复位 · A / B</th><th>手朝</th><th colspan="3">仅图像与指令</th><th colspan="3">另给移动物体名称</th></tr><tr><th></th><th></th>{'<th>不动</th><th>动 A</th><th>动 B</th>'*2}</tr></thead><tbody>{''.join(blocks)}</tbody></table></div>
<h2>04　真实等待（秒）</h2>{clocks}<p>每组 96 次独立问答，端内生成已包含在往返里。这里不执行机器人、不计算任务成功率，也不模拟部署时钟。</p>
<footer>8 个复位 · 48 组不同的前后图 · 192 个独立请求。此处检验条件下的决策变化，不定位模型内部原因。<br>报告摘要 <code>{pin(card)}</code></footer></html>\n'''


def artifacts(card,rows):
    stream = StringIO(newline='')
    writer = csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return {'card.json':enc(card)+b'\n','requests.csv':stream.getvalue().encode(),
            'report.html':render(card,rows).encode('utf8')}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    mode = args.add_mutually_exclusive_group(required=True)
    mode.add_argument('--register',metavar='POLICY_SHA256')
    mode.add_argument('--ledger',type=Path)
    args.add_argument('--plan')
    args.add_argument('--seal')
    dest = args.add_mutually_exclusive_group()
    dest.add_argument('--out',type=Path)
    dest.add_argument('--verify',type=Path)
    opt = args.parse_args()
    if opt.ledger:
        need(opt.plan and opt.seal,'need independent plan and organizer ledger pins')
        card,rows = external(read(opt.ledger),opt.plan,opt.seal)
    else:
        need(opt.plan is None and opt.seal is None,'unexpected seal')
        need(not opt.out and not opt.verify,'registration prints JSON, not a report')
        plan = sdk.register(opt.register)
        sys.stdout.buffer.write(enc(plan)+b'\n')
        print(pin(plan),file=sys.stderr)
        return
    if opt.out or opt.verify:
        emit(opt.out or opt.verify,artifacts(card,rows),opt.verify is not None)
        print(pin(card))
    else:
        sys.stdout.buffer.write(enc(card)+b'\n')


if __name__=='__main__':
    main()
