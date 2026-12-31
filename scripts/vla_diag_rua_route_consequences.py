"""Price a tool choice against measured alternatives. No inference or robot execution.

Only the intention agreeing with the recorded approach has a physical continuation.
An opposite intention is useful evidence about binding, never a second trajectory.
"""
import argparse
import csv
from html import escape
from io import StringIO
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_rua_intent_report as intent
from vla_diag_rua_intent_host import SHARED, enc, need, old, pin, read, roster, task
from vla_diag_rua_midreach_report import emit, table

REFERENCE = '3405cfe3585a6b9e01e585539a8c0a81b8fa8c10c79e973a0adf92178d56f97e'
PLAN = '65834f202f14c41f9a30d5261fa00f3b36ed744f253c42262b3627aefb93951e'
SEAL = '4e2b9ad392a8a632dd10e45be58f31e6d56dcf02ca9c50e7d3dd1b979bec17e6'
LEDGER = SHARED/'codex-385-rua-schema-constrained'/'ledger.json'
CONDITIONS = ('target', 'reference', 'sham')


def branches():
    stats = old.ref.collect()
    need(pin(stats) == REFERENCE and stats['gate'] and stats['crossed'] == 0 and
         old.task.TOOLS == task.TOOLS == ('keep', 'redirect'), 'physical reference drift')
    result = {}
    for group in stats['groups']:
        i = group['index']
        keys = {(x['role'], x['event']): x['key'] for x in old.ref.group(i)['arms'] if x['tool'] == 'keep'}
        for pair in group['pairs']:
            h, e = pair['role'], pair['event']
            k = (i, h, e)
            need(k not in result and i == pair['index'] and pair['condition'] == old.task.condition(e, h)
                 and pair['outcome'] == old.task.contrast(*pair['strict']), 'invalid physical pair')
            result[k] = dict(pair, source=keys[h, e])
    need(len(result) == len({v['source'] for v in result.values()}) == 48, 'partial control library')
    return result


def join(rows, entries, pairs):
    need(len(rows) == len(entries) == 192 and len(pairs) == 48, 'incomplete join')
    out, seen = [], set()
    for row, item in zip(rows, entries, strict=True):
        a, i, h, e, j = item['case']
        key = (a, i, h, e, j)
        need(key == tuple(row[k] for k in ('access', 'reset', 'arm', 'event', 'intent'))
             and row['arm_matches'] is (h == j) and key not in seen, 'misplaced request')
        seen.add(key)
        pair = pairs[i, h, e]
        need(item['images'] == pair['images'] and row['source'] == item['source'] == pair['source'],
             'prefix or picture does not match the source')
        derived = dict(scope='opposite_intent', condition=None, prefix=None, opportunity=None,
                       keep=None, redirect=None, keep_low=None, redirect_low=None, strict=None,
                       low_impact=None, effect=None)
        if j == h:
            k, r = pair['strict']
            kl, rl = pair['low_impact']
            need(row['expected'] == ('redirect' if pair['condition'] == 'target' else 'keep') and
                 row['tool'] in (None, *task.TOOLS), 'wrong tool or intent')
            derived.update(scope='matched', condition=pair['condition'], prefix=pair['prefix'],
                           opportunity=pair['outcome'], keep=k, redirect=r, keep_low=kl, redirect_low=rl)
            if row['tool'] is None:
                derived['effect'] = 'unselected'
            else:
                pos = task.TOOLS.index(row['tool'])
                ok = pair['strict'][pos]
                effect = ('retained' if k else 'rescued') if ok else ('harmed' if k else 'failed_vs_keep')
                derived.update(strict=ok, low_impact=pair['low_impact'][pos], effect=effect)
        out.append(dict(row, **derived))
    need(seen == {(a, *case, j) for case in pairs for a in task.ACCESS for j in (0, 1)}, 'panel mismatch')
    return out


def summarize(rows):
    """No fallback. Unknown outcome and net effect remain unassigned on invalid replies."""
    n = len(rows)
    need(n and all(x['scope'] == 'matched' for x in rows), 'cannot score opposite approaches')
    keep = sum(x['keep'] for x in rows)
    selected = [x for x in rows if x['strict'] is not None]
    passed = sum(x['strict'] for x in selected)
    effect = {k: sum(x['effect'] == k for x in rows) for k in
              ('rescued', 'harmed', 'retained', 'failed_vs_keep', 'unselected')}
    opp = {k: sum(x['opportunity'] == k for x in rows) for k in ('redirect_only', 'keep_only', 'both', 'neither')}
    net = None if effect['unselected'] else passed - keep
    need(sum(opp.values()) == sum(effect.values()) == n and len(selected) + effect['unselected'] == n
         and passed == effect['rescued'] + effect['retained'] and effect['rescued'] <= opp['redirect_only']
         and effect['harmed'] <= opp['keep_only'] and (net is None or net == effect['rescued'] - effect['harmed']),
         'inconsistent rescue accounting')
    return dict(n=n, selected=len(selected), strict_passes=passed, low_impact_passes=sum(x['low_impact'] for x in selected),
                opportunities=opp, effects=effect, net_vs_keep=net,
                rule_right_strict_failure=sum(x['correct'] and not x['strict'] for x in selected),
                rule_wrong_strict_pass=sum(not x['correct'] and x['strict'] for x in selected),
                controls=dict(keep=keep, redirect=sum(x['redirect'] for x in rows),
                              movement_rule=sum(x[x['expected']] for x in rows),
                              hindsight_upper=n-opp['neither']))


def compare(plain, assisted):
    def index(rows):
        m = {r['source']: r for r in rows}
        need(len(m) == len(rows) == 48, 'duplicate comparison key')
        return m
    left, right = index(plain), index(assisted)
    need(left.keys() == right.keys(), 'mismatched comparison')
    counts = dict(gained=0, lost=0, retained=0, neither=0, unselected=0)
    for k, row in left.items():
        need(row['prefix'] == right[k]['prefix'] and row['prefix'], 'not the same physical approach')
        u, v = row['strict'], right[k]['strict']
        label = ('unselected' if None in (u, v) else 'retained' if u and v else 'gained' if v else
                 'lost' if u else 'neither')
        counts[label] += 1
    return counts


def audit(doc, plan, seal):
    card, questions = intent.external(doc, plan, seal)
    rows = join(questions, roster(), branches())
    panels, matched = {}, {}
    for mode in task.ACCESS:
        part = matched[mode] = [x for x in rows if x['access'] == mode and x['scope'] == 'matched']
        resets = {str(i): summarize([r for r in part if r['reset'] == i]) for i in old.task.INDICES}
        env = {c: summarize([r for r in part if r['condition'] == c]) for c in CONDITIONS}
        need(len(part) == 48 and all(x['n'] == 16 for x in env.values()) and
             len(resets) == 8 and all(x['n'] == 6 for x in resets.values()), 'unbalanced sample')
        panels[mode] = dict(all=summarize(part), conditions=env, resets=resets)
    need(panels['visual']['all']['controls'] == panels['sensor']['all']['controls'], 'different controls')
    report = dict(version='same-view-route-lookup-v1', evidence='matched_branch_lookup_only',
                  physical_reference=REFERENCE, intent_card=card, intent_digest=pin(card), details=pin(rows),
                  routes=panels, visual_to_sensor=compare(matched['visual'], matched['sensor']))
    return report, rows


def render(report):
    card, routes = report['intent_card'], report['routes']
    names = {'visual': '仅图像与指令', 'sensor': '另给移动事实（特权）'}
    labels = {'target': '目标移动', 'reference': '只动参照物', 'sham': '没有移动'}
    def numbers(x):
        e, o = x['effects'], x['opportunities']
        def fraction(a, b):
            return f'{a}/{b}' if b else '—'
        return [fraction(e['rescued'], o['redirect_only']), fraction(e['harmed'], o['keep_only']),
                x['strict_passes'], x['low_impact_passes'], e['unselected'],
                '未定' if x['net_vs_keep'] is None else f"{x['net_vs_keep']:+d}"]
    top, by_event, pairs = [], [], []
    for a, name in names.items():
        top.append([name, *numbers(routes[a]['all'])])
        for cond, label in labels.items():
            by_event.append([name, label, *numbers(routes[a]['conditions'][cond])])
        q = card['results'][a]
        pairs.append([name, q['questions']['passed'], q['changed_pairs']['both_correct'], q['static_pairs']['passed'],
                      f"{card['timing_ns'][a]['roundtrip']/1e9:.3f}"])
    cols = ['救回 / 可救', '改坏 / 有风险', '严格通过数', '低影响通过数', '未选', '净变化']
    base = routes['visual']['all']['controls']
    flow = report['visual_to_sensor']
    title = ('Qwen3-VL-2B-Instruct · 语法受限工具选择' if card['identity']['seal'] == SEAL else
             '策略 ' + escape(card['identity']['policy'][:12]))
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>改道的收益与代价 · VLA-Diag</title><style>
body{{margin:auto;max-width:960px;padding:24px clamp(16px,4vw,52px);font:16px/1.6 system-ui,sans-serif;color:#153745;background:#fbfaf5}}
header{{border-top:5px solid #126957;padding-top:14px}}h1,h2{{line-height:1.35}}h1{{font-size:clamp(26px,4vw,36px)}}h2{{font-size:21px;margin:28px 0 12px}}
.scroll{{overflow:auto}}table{{border-collapse:collapse;background:white;white-space:nowrap;font-size:14px;width:100%;font-variant-numeric:tabular-nums}}
td,th{{padding:10px;text-align:right;border-bottom:1px solid #d4dfdc}}td:first-child,th:first-child{{text-align:left}}th{{background:#163e4a;color:white}}
section td:nth-child(2){{color:#08684c;background:#e0f2ea;font-weight:bold}}section td:nth-child(3){{color:#973e19;background:#ffebdc;font-weight:bold}}
small,footer{{font-size:14px;color:#425e62}}code{{overflow-wrap:anywhere}}b{{color:#8a3a1f}}@media print{{body{{padding:0}}td,th{{padding:4px;font-size:10px}}h2{{break-after:avoid}}}}</style>
<header><small>VLA-DIAG　/　{title}</small><h1>改道救回了几次，又改坏了几次？</h1>
<p><b>已测路线查表，不是新的机器人执行。</b> 同一条接近轨迹在第 16 拍分成保持和改道，两条都由固定小脑实跑过。这里只查手正朝请求物体伸去的 48 格。另 48 格问的是另一件物体，不能借用这条轨迹。</p></header>
<h2>01　与全部保持相比 · 每行 48 格</h2><section>{table(['输入权限', *cols], top)}</section>
<p>救回指原路线失败、选择改道后通过。改坏恰好相反。净变化按严格判据计算。未选不代填，存在未选则不报净变化。两行使用相同的 48 格，不能相加。</p>
<p>严格通过数：全保持 <strong>{base['keep']}</strong>，全改道 <strong>{base['redirect']}</strong>，按目标是否移动选路 <strong>{base['movement_rule']}</strong>，事后挑成功路线的上界 <strong>{base['hindsight_upper']}</strong>。最后一项事先知道结局，不是可部署的策略。</p>
<h2>02　哪些变化触发了误改？ · 每行 16 格</h2>{table(['输入权限', '环境', *cols], by_event)}
<p>另给移动事实后，严格结果有 {flow['gained']} 格由败转胜，{flow['lost']} 格由胜转败，{flow['retained']} 格都过，{flow['neither']} 格都未过，{flow['unselected']} 格缺少选择。特权输入只用于对照。</p>
<h2>03　回到完整的同图双问 · 每行 96 问</h2>{table(['输入权限','单问正确 /96','移动双问均对 /32','静止双问均对 /16','往返总秒数'], pairs)}
<p>只有 8 个复位。对每对前后图先后独立询问两个目标，画面相同。移动时两问应选相反工具，静止时都应保持。往返包含生成，不计机器人执行、复制分支时间或部署节拍。</p>
<footer>逐项核对：requests.csv　·　可复算摘要：card.json<br>报告摘要 <code>{pin(report)}</code></footer></html>\n'''


def artifacts(report, rows):
    out = StringIO(newline='')
    w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    return {'requests.csv': out.getvalue().encode(), 'card.json': enc(report)+b'\n',
            'report.html': render(report).encode()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--example', action='store_true')
    mode.add_argument('--ledger', type=Path)
    cli.add_argument('--plan')
    cli.add_argument('--seal')
    dst = cli.add_mutually_exclusive_group()
    dst.add_argument('--out', type=Path)
    dst.add_argument('--verify', type=Path)
    args = cli.parse_args()
    if args.example:
        need(args.plan is args.seal is None, 'example pins are fixed')
        report, rows = audit(read(LEDGER), PLAN, SEAL)
    else:
        need(args.plan and args.seal, 'need independent organizer pins')
        report, rows = audit(read(args.ledger), args.plan, args.seal)
    if args.out or args.verify:
        emit(args.out or args.verify, artifacts(report, rows), args.verify is not None)
    print('Matched route lookup only; no robot execution. Per access: 48 matched, 48 intention only.')
    for name, part in report['routes'].items():
        x = part['all']
        print(name, 'rescued', x['effects']['rescued'], '/', x['opportunities']['redirect_only'],
              'harmed', x['effects']['harmed'], '/', x['opportunities']['keep_only'],
              'strict passes', x['strict_passes'], 'unselected', x['effects']['unselected'], 'net', x['net_vs_keep'])
    print('SHA256', pin(report))


if __name__ == '__main__':
    main()
