"""Count where changing intervention *locations* can help, separately from changing volume.

Every option has a verified binary strict verdict. Assignments are retrospective,
not policies. One bit is an intervention decision, not equal time or equal work.
"""
import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
from io import StringIO
from itertools import product
from math import comb, prod
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_rua_midreach_report as online
import vla_diag_rua_route_consequences as routes
from vla_diag_rua_intent_host import SHARED, enc, need, pin, read

HYBRID = '6dcb768efc83cf5a5f704c35ce056aeadfad62e6cda69a0c2e86b84507ed76b6'
ONLINE = 'e70e69b993e02c4dc596c155a0c3ea044ab173ecdccf32c724d25b0747283fa3'
LOOKUP = 'cfab02a96407cfc7802bf21609ebbc0154485ee66d70078e637e99b38657597a'


def counts(group, mask):
    # Each cell: strict without / with intervention, chosen, different command stream.
    correct = sum(cell[int(bit)] for cell, bit in zip(group, mask, strict=True))
    changed = sum(bit and cell[3] for cell, bit in zip(group, mask, strict=True))
    return sum(mask), changed, correct, int(correct == len(group))


def combine(blocks):
    """Integer convolution over independent assignment bits, not independent data."""
    acc = Counter({(0, 0, 0, 0): 1})
    for block in blocks:
        nxt = Counter()
        for (k, e, s, g), ways in acc.items():
            for (a, b, c, d), n in block.items():
                nxt[k+a, e+b, s+c, g+d] += ways*n
        acc = nxt
    return acc


def project(dist, effective=None):
    by_k = defaultdict(Counter)
    for (k, e, s, g), ways in dist.items():
        if effective is None or effective == e:
            by_k[k][s, g] += ways
    return by_k


def describe(hist, observed=None):
    mass = sum(hist.values())
    def metric(index):
        vals = [key[index] for key in hist]
        mean = Fraction(sum(key[index]*v for key, v in hist.items()), mass)
        return dict(low=min(vals), high=max(vals), mean=[mean.numerator, mean.denominator])
    result = dict(assignments=mass, strict=metric(0), whole=metric(1))
    if observed is not None:
        need(hist[observed] > 0, 'observed joint result is unattainable')
        s, _ = observed
        ties = [g for score, g in hist if score == s]
        result.update(same_strict=sum(hist[s, g] for g in ties), whole_at_same_strict=[min(ties), max(ties)],
                      same_joint=hist[observed], histogram=[[a, b, v] for (a, b), v in sorted(hist.items())])
    return result


def check_curve(groups, curve):
    """Independent checks: sorted marginal gains, group-only bounds and forced choices."""
    flat = [row for group in groups for row in group]
    n = len(flat)
    base = sum(x[0] for x in flat)
    gains = sorted(int(r[1])-int(r[0]) for r in flat)
    bounds = {0: (0, 0)}
    favorable = Counter()
    for group in groups:
        # To pass a whole group, some choices must be made, some must be avoided.
        force = sum(not b and a for b, a, _, _ in group)
        avoid = sum(b and not a for b, a, _, _ in group)
        possible = all(b or a for b, a, _, _ in group)
        new = {}
        for used in range(len(group)+1):
            # At least one joint success is possible if forced choices fit. All subsets
            # succeed only when each non-neutral choice is fixed by the quota.
            upper = int(possible and force <= used <= len(group)-avoid)
            lower = int(possible and (not force or used == len(group)) and (not avoid or used == 0))
            for k, (lo, hi) in bounds.items():
                a, b = new.get(k+used, (len(groups)+1, -1))
                new[k+used] = min(a, lo+lower), max(b, hi+upper)
        bounds = new
        if possible:
            for k in range(force, n-avoid+1):
                favorable[k] += comb(n-force-avoid, k-force)
    for k, point in enumerate(curve):
        strict, whole = point['strict'], point['whole']
        need(point['assignments'] == comb(n, k) and strict['low'] == base+sum(gains[:k]) and
             strict['high'] == base+sum(gains[n-k:]) and
             Fraction(*strict['mean']) == base+Fraction(k*sum(gains), n) and
             (whole['low'], whole['high']) == bounds[k] and
             Fraction(*whole['mean']) == Fraction(favorable[k], comb(n, k)), 'independent curve check failed')


def analyze(groups):
    need(groups and all(1 <= len(g) <= 6 for g in groups) and sum(map(len, groups)) <= 48,
         'expected one or more small, complete groups')
    blocks, local, actual = [], [], []
    for group in groups:
        for cell in group:
            need(len(cell) == 4 and all(type(v) is bool for v in cell), 'unknown or non-binary cell')
            need(cell[3] or cell[0] == cell[1], 'unchanged command produced a different verdict')
        truth = counts(group, [r[2] for r in group])
        block = Counter(counts(group, mask) for mask in product((False, True), repeat=len(group)))
        actual.append(truth)
        blocks.append(block)
        local.append({k: v for k, v in block.items() if k[0] == truth[0]})
    k, effective, strict, whole = map(sum, zip(*actual))
    n = sum(map(len, groups))
    dist = combine(blocks)
    hist = project(dist)
    need(sum(dist.values()) == 2**n and set(hist) == set(range(n+1)), 'incomplete assignment space')
    curve = [describe(hist[i]) for i in range(n+1)]
    check_curve(groups, curve)
    same = describe(hist[k], (strict, whole))
    tight = describe(project(dist, effective)[k], (strict, whole))
    per = describe(project(combine(local))[k], (strict, whole))
    possible = sum(r[3] for g in groups for r in g)
    need(tight['assignments'] == comb(possible, effective)*comb(n-possible, k-effective) and
         per['assignments'] == prod(comb(len(g), t[0]) for g, t in zip(groups, actual, strict=True)),
         'restricted assignment count drift')
    upper = sum(b or a for g in groups for b, a, _, _ in g)
    rate_bound, tight_bound = same['strict']['high'], tight['strict']['high']
    need(strict <= tight_bound <= rate_bound <= upper == max(row['strict']['high'] for row in curve),
         'inconsistent nested constraints')
    gap = dict(count=upper-rate_bound, changed_count=rate_bound-tight_bound,
               placement=tight_bound-strict, total=upper-strict)
    return dict(n=n, resets=len(groups), opportunities_to_change=possible, actual=dict(uses=k, changed=effective,
                strict=strict, whole=whole), best_strict=upper, gap=gap, fixed_count=same,
                fixed_count_and_changed=tight, fixed_per_reset=per, curve=curve), hist


def hybrid_groups():
    sys.path.insert(0, str(SHARED/'codex-377-rua-delegation-counterfactual'))
    import read377 as h
    plan, rows, lookup = h.lock()
    summary, table = h.report(plan, rows, lookup, h.read(h.HERE/'forced.json.gz'))
    need(pin(summary) == HYBRID and enc(summary) == enc(h.read(h.HERE/'summary.json')) and
         (h.HERE/'requests.csv').read_bytes().replace(b'\r\n', b'\n') == table, 'hybrid record drift')
    cells = {}
    for c, row, item in zip(plan['cells'], rows, csv.DictReader(StringIO(table.decode())), strict=True):
        q = c['index'], c['role']
        need(q == (int(item['index']), int(item['role'])) and q not in cells and
             row['requested'] is (c['source'] == 'observed'), 'intervention identity drift')
        direct = lookup[c['request'], 'direct']['motion']['commands']
        wrote = lookup[c['request'], 'hybrid']['motion']['commands']
        # A full-skill verdict is deliberately never read as a returned-prefix verdict.
        if c['source'] == 'observed':
            alt = wrote
        elif c['source'] == 'identical':
            need(c['offers'][0] == c['offers'][1] == direct, 'not an identical proposal')
            alt = direct
        else:
            need(c['source'] == 'missing' and h.valid(c['expected']), 'unverified supplement')
            alt = c['expected']
        b = row['modes']['direct']['strict']
        need(item['always'] in ('True', 'False'), 'unmeasured grant')
        a = item['always'] == 'True'
        selected = row['requested']
        need((alt if selected else direct) == wrote and
             (a if selected else b) is row['modes']['hybrid']['strict'], 'not the executed hybrid')
        cells[q] = (b, a, selected, alt != direct)
    need(len(cells) == 32, 'incomplete grant panel')
    return [[cells[i, j] for j in (0, 1)] for i in range(16)]


def route_groups(rows, mode=None):
    cells = {}
    for r in rows:
        if mode is not None:
            if r['access'] != mode or r['scope'] != 'matched':
                continue
            need(r['arm'] == r['intent'], 'wrong intention')
            q = r['reset'], r['arm'], r['event']
        else:
            q = r['index'], r['role'], r['event']
        need(q not in cells and r['tool'] in ('keep', 'redirect') and r['strict'] is r[r['tool']],
             'missing, repeated or invalid tool selection')
        # read378.assess checks different writes at tick 17 for every physical pair.
        cells[q] = (r['keep'], r['redirect'], r['tool'] == 'redirect', True)
    keys = [[(i, j, e) for j in (0, 1) for e in routes.old.task.EVENTS] for i in routes.old.task.INDICES]
    need(set(cells) == {q for group in keys for q in group}, 'wrong reset roster')
    return [[cells[q] for q in group] for group in keys]


def examples():
    h = hybrid_groups()
    live, real = online.example()
    need(pin(live) == ONLINE, 'online drift')
    card, rows = routes.audit(read(routes.LEDGER), routes.PLAN, routes.SEAL)
    need(pin(card) == LOOKUP, 'lookup drift')
    return {'hybrid_prefix': (HYBRID, h), 'online_route': (ONLINE, route_groups(real)),
            **{'lookup_'+a: (LOOKUP, route_groups(rows, a)) for a in routes.task.ACCESS}}


def participant(ledger, registration, seal):
    reference = read(routes.LEDGER)
    need(registration != routes.PLAN and seal != routes.SEAL and
         ledger['plan']['policy'] != reference['plan']['policy'], 'reserved example identity')
    card, rows = routes.audit(ledger, registration, seal)
    for x, y in zip(ledger['records'], reference['records'], strict=True):
        need(x['turn']['packet'] == y['turn']['packet'] and x['turn'] != y['turn'], 'wrong packet or reused example')
    return {'lookup_'+a: (pin(card), route_groups(rows, a)) for a in routes.task.ACCESS}


def render(report):
    labels = {'hybrid_prefix': ('Hybrid · 首帧委托后交回', '委托', '直控', '两个相反指令都过'),
              'online_route': ('8B 在线工具 · 停表控制', '改道', '保持', '双向 × 三种环境全过'),
              'lookup_visual': ('2B 查表 · 普通视觉', '改道', '保持', '双向 × 三种环境全过'),
              'lookup_sensor': ('2B 查表 · 额外移动事实（特权）', '改道', '保持', '双向 × 三种环境全过')}
    def span(lo, hi):
        return str(lo) if lo == hi else f'{lo}–{hi}'
    def bounds(metric):
        return span(metric['low'], metric['high'])
    def tile(key, item):
        name, use, baseline, unit = labels[key]
        n, obs, curve = item['n'], item['actual'], item['curve']
        k, s, g = obs['uses'], obs['strict'], obs['whole']
        top, tight = item['fixed_count'], item['fixed_count_and_changed']
        lo, hi = top['whole_at_same_strict']
        best = [j for j, v in enumerate(curve) if v['strict']['high'] == item['best_strict']]
        def x(j):
            return 36+344*j/n
        def y(a):
            return 22+153*(1-a/n)
        upper = [f"{x(j):.2f},{y(v['strict']['high']):.2f}" for j, v in enumerate(curve)]
        lower = [f"{x(j):.2f},{y(v['strict']['low']):.2f}" for j, v in enumerate(curve)]
        if key.startswith('lookup_') and report.get('participant'):
            name = name.replace('2B', '外部策略')
        caption = f"{use} {k} 次，严格通过 {s}/{n}。同次数最多 {top['strict']['high']}。"
        return f'''<article><h2>{name}</h2><p>{caption}</p>
<svg viewBox="0 0 410 210" role="img" aria-label="{caption}"><title>{caption}</title>
<path stroke="#abc1c3" stroke-dasharray="3 3" d="M36 22H380M36 98.5H380"/>
<path fill="none" stroke="#719096" d="M36 22V175H380"/>
<polygon fill="#d4ede5" points="{' '.join(upper+lower[::-1])}"/>
<polyline stroke="#057267" stroke-width="2.5" fill="none" points="{' '.join(upper)}"/>
<polyline stroke="#61858b" stroke-width="1.5" fill="none" points="{' '.join(lower)}"/>
<path stroke="#b14b20" stroke-dasharray="4 3" d="M{x(k):.2f} 175V{y(s):.2f}"/>
<circle cx="{x(k):.2f}" cy="{y(s):.2f}" r="5" fill="#b14b20" stroke="white" stroke-width="1.5"/>
<g font-size="13" fill="#264a56"><text x="9" y="27">{n}</text><text x="9" y="103">{n//2}</text>
<text x="17" y="179">0</text><text x="36" y="197" text-anchor="middle">0</text>
<text x="208" y="197" text-anchor="middle">{use}次数</text><text x="380" y="197" text-anchor="middle">{n}</text></g></svg>
<p>全部{baseline}时通过 {curve[0]['strict']['high']} 格。若事先知道两条路线的结局，{use} {min(best)}–{max(best)} 次才可能达到 {item['best_strict']}/{n}。</p>
<p><b>同为 {k} 次{use}、{s} 格通过</b>，整组通过数为 {span(lo, hi)}。实际 {g}/{item['resets']} 组（{unit}）。</p>
<small>再限定 {obs['changed']} 次真正改令：严格通过 {bounds(tight['strict'])}。仅限制每组{use}次数不变：{bounds(item['fixed_per_reset']['strict'])}。</small></article>'''
    tiles = ''.join(tile(k, v) for k, v in report['panels'].items())
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>VLA-Diag · 交权和改道的次数</title><style>
*{{box-sizing:border-box}}body{{margin:auto;padding:clamp(15px,4vw,48px);max-width:1080px;color:#13384b;background:#f7f7f2;font:16px/1.56 system-ui,sans-serif}}
header{{border-top:5px solid #076b62;padding-top:13px}}h1{{font-size:clamp(25px,4vw,34px);margin:12px 0}}p{{margin:8px 0}}main{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:20px 0}}
article{{background:white;border:1px solid #d7e1df;border-radius:7px;padding:17px}}h2{{font-size:19px;margin:0 0 9px}}svg{{width:100%;display:block}}b{{color:#00685e}}strong{{color:#a9441c}}small,footer{{font-size:14px;color:#41606b}}code{{overflow-wrap:anywhere}}
@media(max-width:750px){{main{{grid-template-columns:1fr}}}}@media print{{article{{break-inside:avoid}}body{{padding:0;font-size:12px}}}}</style>
<header><small>VLA-DIAG　/　RUA　·　已知双分支结局后的分析</small><h1>次数不变，只改在哪些请求上出手，能多成功几次？</h1>
<p>横轴是委托或改道次数，纵轴是严格通过数。<b>绿色带</b>表示把同样次数分给不同请求时的最低到最高值。<strong>橙点</strong>是原选择；查表点不是机器人新实跑。</p></header>
<main>{tiles}</main><footer>整组要求同一复位的全部条件都过。这里统计的是分配方式，不是独立样本或可部署的策略。次数相同不等于指令、时钟或算力相同；不能跨协议排名。<br>报告摘要 <code>{pin(report)}</code></footer></html>\n'''


def artifacts(panels):
    report = dict(schema='retrospective-intervention-quota-v1', new_executions=0, panels={})
    if 'hybrid_prefix' not in panels:
        report['participant'] = True
    stream = StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['panel', 'interventions', 'strict', 'whole_resets', 'assignments'])
    for name, (source, groups) in panels.items():
        data, hist = analyze(groups)
        report['panels'][name] = dict(source=source, cells=pin(groups), **data)
        for k in sorted(hist):
            for (s, w), n in sorted(hist[k].items()):
                writer.writerow([name, k, s, w, n])
    report['joint_csv'] = routes.old.sha(stream.getvalue().encode())
    return report, {'card.json': enc(report)+b'\n', 'joint.csv': stream.getvalue().encode(),
                    'report.html': render(report).encode()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--example', action='store_true')
    mode.add_argument('--ledger', type=Path)
    cli.add_argument('--plan')
    cli.add_argument('--seal')
    dest = cli.add_mutually_exclusive_group()
    dest.add_argument('--out', type=Path)
    dest.add_argument('--verify', type=Path)
    args = cli.parse_args()
    if args.example:
        need(args.plan is args.seal is None, 'fixed example pins')
        panels = examples()
    else:
        need(args.plan and args.seal, 'missing independent registration or seal')
        panels = participant(read(args.ledger), args.plan, args.seal)
    report, files = artifacts(panels)
    if args.out or args.verify:
        routes.emit(args.out or args.verify, files, args.verify is not None)
    print('Retrospective counts only. One intervention is not a unit of time.')
    for name, item in report['panels'].items():
        print(name, item['actual'], 'best with same count', item['fixed_count']['strict']['high'],
              'best with both counts fixed', item['fixed_count_and_changed']['strict']['high'], 'gap', item['gap'])
    print('SHA256', pin(report))


if __name__ == '__main__':
    main()
