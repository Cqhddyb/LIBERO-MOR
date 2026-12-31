"""Scheduled-population bounds for the one unverified replay. Never impute a point outcome."""
import argparse
from collections import Counter
import csv
from html import escape
import io
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import finish372 as u
from finish372 import HERE, a, enc, f, need, pin, read
import vla_diag_rua_execution_card as card

MODES = a.MODES
LABELS = ('标定后原生执行','缺失起始 x','推移命令减半','缺失与衰减叠加')
FIELDS = ('strict','low_impact','touched','protected','relation20','released20','safe','lost')


def merge(p,tail):
    pilot = a.verify(p,'pilot')
    need(pin(pilot)=='3a9cf01ca634db79ffd81cbdeeba3440c2e3dc362da6fdaa9b3925fc1f92406e','pilot drift')
    all_rows = pilot['records']+tail
    by_id = {r['key']:r for r in all_rows}
    need(len(all_rows)==len(by_id)==120 and u.UNKNOWN in by_id,'partial or duplicate')
    need(set(by_id)=={c['key'] for c in p['cells']},'wrong key set')
    rows = []
    result = a.fit()
    for c in sorted(p['cells'],key=lambda x:(x['index'],x['role'],MODES.index(x['mode']))):
        i,j,k = c['index'],c['role'],c['key']
        job = a.task.generate(i,j)[0]
        start = a.source()[i]['screens'][j]['start']
        r = by_id[k]
        meta = dict(index=i,role=j,mode=c['mode'],surface=job['room'],pair='+'.join(job['items'][:2]),
                    target=job['semantic'][0],key=k,phase=c['phase'],direction=1 if (start['gap_um']>0)==(j==0) else -1)
        if k==u.UNKNOWN:
            need(r['status']=='replay_initialization_failed' and 'motion' not in r,'unverified status lost')
            rows.append(dict(**meta,status=r['status'],values=None))
            continue
        verdict = a.score(r,c,result)
        reduced = dict(r,route={k:v for k,v in r['route'].items() if k!='branch'})
        v = card.check(reduced,k,start,j,c['mode'])
        need(v['strict']==verdict['strict'] and v['direction']==meta['direction'],'host and card disagree')
        rows.append(dict(**meta,status='verified',values=v))
    first,prefix = 0,0
    for n in range(0,120,8):
        group = [by_id[r['key']] for r in rows[n:n+8]]
        need(len({r['x_um'] for r in group if r['key']!=u.UNKNOWN})==1 and
             len({r['motion']['commands'] if r['key']!=u.UNKNOWN else r['written'] for r in group})==8,
             'mismatched sensor or duplicate controls')
        for four in (group[:4],group[4:]):
            u.check_group(four)
            for left,right in zip(four[:2],four[2:]):
                if right['key']==u.UNKNOWN:
                    continue
                prefix += 1
                first += left['step']['state91']!=right['step']['state91']
    need(prefix==59,'missing prefix comparison')
    return rows,dict(paired=prefix,changed_state=first,scheduled=60)


def range_of(a1,b1):
    """Extrema of counts and signed fractions for the *same* absent outcome."""
    if type(a1) is dict:
        need(set(a1)==set(b1),'unmatched keys')
        return {k:range_of(v,b1[k]) for k,v in a1.items()}
    if type(a1) is list:
        need(len(a1)==len(b1)==2 and a1[1]==b1[1]>0,'different denominator')
        return dict(numerators=range_of(a1[0],b1[0]),denominator=a1[1])
    need(type(a1) is type(b1) is int,'non-integer count')
    return sorted([a1,b1])


def endpoints(vectors):
    """All four outcomes in fixed C,M,A,B order, two requests per physical reset."""
    need(len(vectors)==4 and len(vectors[0])%2==0 and all(len(x)==len(vectors[0]) for x in vectors) and
         all(v is None or type(v) is bool for x in vectors for v in x) and
         sum(v is None for x in vectors for v in x)<=1,'requires paired binary outcomes and at most one missing')
    def extreme(bit):
        complete = [[bit if x is None else x for x in mode] for mode in vectors]
        both = {k:sum(v[i] and v[i+1] for i in range(0,len(v),2)) for k,v in zip(MODES,complete)}
        return dict(counts={k:sum(v) for k,v in zip(MODES,complete)},both_roles=both,
                    contrasts=card.contrasts(complete))
    return range_of(extreme(False),extreme(True))


def outcomes(rows,field='strict'):
    return [[None if r['values'] is None else r['values'][field] for r in rows if r['mode']==m] for m in MODES]


def describe(rows):
    result = {}
    for m in MODES:
        sample = [r['values'] for r in rows if r['mode']==m]
        yes = [r for r in sample if r is not None]
        unknown = len(sample)-len(yes)
        counts = card.describe(yes) if yes else None
        intervals = {}
        for k in FIELDS:
            n = sum(r[k] for r in yes)
            intervals[k] = [n,n+unknown]
        result[m] = dict(scheduled=len(sample),unknown=unknown,bounds=intervals,verified_only=counts)
    return result


def compute():
    p,result = a.lock(),a.fit()
    tail = u.verify(p,result)
    rows,prefix = merge(p,tail)
    counts = dict(Counter(r['status'] for r in rows))
    need(counts=={'verified':119,'replay_initialization_failed':1},'unexpected missingness')
    by = {key:{str(t):describe([r for r in rows if r[key]==t]) for t in sorted({r[key] for r in rows})}
          for key in ('surface','pair','direction')}
    per_reset = []
    for i in f.TEST:
        subset = [r for r in rows if r['index']==i]
        x = endpoints(outcomes(subset))
        per_reset.append(dict(index=i,counts=x['counts'],interaction=x['contrasts']['interaction']))
    strict = endpoints(outcomes(rows))
    arms = describe(rows)
    need(all(arms[k]['bounds']['strict']==strict['counts'][k] for k in MODES),'different population')
    summary = dict(schema='rua-execution-partial-v1',plan=pin(p),stopped=u.SPENT,tail=pin(tail),
                   pilot=pin(a.verify(p,'pilot')),remaining=pin(read(u.LATE)),scheduled=120,resets=15,requests=30,
                   complete_score_admitted=False,status=counts,unverified=u.UNKNOWN,prefix=prefix,arms=arms,
                   strict=strict,low_impact=endpoints(outcomes(rows,'low_impact')),by=by,by_reset=per_reset,
                   rows=pin(rows))
    return summary,rows


def table(rows):
    data = io.StringIO(newline='')
    writer = None
    for r in rows:
        item = {k:v for k,v in r.items() if k!='values'}
        item.update(r['values'] or {})
        if not writer:
            writer = csv.DictWriter(data,fieldnames=list(item),lineterminator='\n')
            writer.writeheader()
        writer.writerow(item)
    return data.getvalue().encode('ascii')


def show(pair):
    lo,hi = pair
    return str(lo) if lo==hi else f'{lo}–{hi}'


def effect(d):
    lo,hi = [100*x/d['denominator'] for x in d['numerators']]
    return f'{lo:+.1f}' if lo==hi else f'[{lo:+.1f}, {hi:+.1f}]'


def html(c):
    nc = c['requests']
    out = ['''<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>执行诊断 · 标定、缺测与推移偏差</title><style>
body{margin:auto;padding:4vw;max-width:1040px;font:16px/1.65 system-ui,sans-serif;color:#122d3b;background:#f6f7f3}
h1{font-size:clamp(24px,4.2vw,42px);line-height:1.25}h2{font-size:1.25rem;margin:2rem 0 .6rem}b{color:#00685d}
section{background:white;padding:12px;border-radius:12px;overflow:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;white-space:nowrap}td,th{text-align:right;border-bottom:1px solid #dfe7eb;padding:9px}td:first-child,th:first-child{text-align:left}th,small,footer{font-size:14px;color:#455b6b}footer{margin:2rem 0;overflow-wrap:anywhere}em{font-style:normal;color:#894100}aside{background:#fff2db;padding:.8rem 1rem;border-left:4px solid #cd832f}i{height:6px;background:#038172;display:block}span{display:block;background:#e6efee}</style>
<body><b>VLA-Diag　/　双因素动作诊断</b><h1>选对目标后，动作是否仍然可靠？</h1>
<p>15 个起点，每个起点两条相反指令。给定正确的物体与位置档，比较相同 64 条示教拟合的动作头。没有视觉选位、语言理解或交权决策。</p>
<aside>120 局全部执行，119 局独立回放一致。81 号起点第一条指令在衰减组的回放初始化失败。保留这一个未知数；下列范围是缺失结果的上下界，不是置信区间。</aside>
<h2>完成情况</h2><section><table><tr><th>条件<th>严格成功 / 30<th>低影响 / 30<th>双向完成 / 15<th>触及目标 / 30<th>末窗释放对齐 / 30''']
    for mode,label in zip(MODES,LABELS):
        r = c['arms'][mode]['bounds']
        lo = r['strict'][0]
        out.append(f"<tr><td>{label}<td><b>{show(r['strict'])}/{nc}</b><span><i style='width:{100*lo/nc:.2f}%'></i></span>"
                   f"<td>{show(r['low_impact'])}<td>{show(c['strict']['both_roles'][mode])}"
                   f"<td>{show(r['touched'])}<td>{show(r['released20'])}")
    out.append('</table></section><small>色条为严格成功下界。低影响最多容许两拍保护物接触，不能放宽其位移和倾倒限制。</small>')
    out.append('<h2>同一请求的成败迁移</h2><section><table><tr><th>原条件 → 新条件<th>保持成功<th>失去成功<th>转为成功<th>均失败<th>净变化 (pp)')
    stats = c['strict']['contrasts']
    for k,label in [('missing_native','标定 → 缺失'),('missing_attenuated','衰减 → 双扰动'),
                    ('attenuation_observed','标定 → 衰减'),('attenuation_missing','缺失 → 双扰动'),('both','标定 → 双扰动')]:
        v = stats[k]
        out.append('<tr><td>'+label+''.join('<td>'+show(v[t]) for t in ('kept','lost','gained','neither'))+
                   '<td>'+effect(dict(numerators=v['delta'],denominator=nc)))
    out.append('</table></section><p>缺失起始 x 的平均变化 <b>'+effect(stats['missing_effect'])+'</b> pp，推移衰减 <b>'+
               effect(stats['attenuation_effect'])+'</b> pp，差中之差 <b>'+effect(stats['interaction'])+
               '</b> pp。一个未知格在各项里同步变化，不能把各列上界相加。交互受成功率上下限影响，不等于内部机制证据。</p>')
    out.append('<h2>末态失败分类 · 仅统计已核验事件</h2><section><table><tr><th>条件<th>未触及目标<th>推移不足<th>过冲<th>其他门槛<th>严格成功<th>未知')
    for mode,label in zip(MODES,LABELS):
        r = c['arms'][mode]
        out.append('<tr><td>'+label+''.join('<td>'+str(r['verified_only']['stages'][t]) for t in card.BUCKETS)+
                   '<td><em>'+str(r['unknown'])+'</em>')
    out.append('</table></section><small>先看是否接触，再按推移方向判断相对参照初始深度的 ±20 mm 区间。其他门槛包括释放、支撑、路径安全等。</small>')
    out.append('<h2>工作面、物体组合与方向</h2><section><table><tr><th>严格成功'+''.join('<th>'+s for s in LABELS))
    for key in ('surface','pair','direction'):
        for name,group in sorted(c['by'][key].items()):
            title = ('世界 x 正向' if name=='1' else '世界 x 负向') if key=='direction' else name
            out.append('<tr><td>'+escape(title)+''.join(f"<td>{show(group[m]['bounds']['strict'])}/{group[m]['scheduled']}" for m in MODES))
    out.append('</table></section><p>两个物体组合对本轮动作拟合未见，不能推断基础模型的训练暴露。两工作面共享任务类型，但安装、布置偏差等条件都可能变化。</p>')
    out.extend(['<footer>每局 280 拍，模拟 14 秒。停表控制不衡量部署实时性。公开信号不能独立认证私有原始采集。',
                f"<br>计划 {c['plan']}<br>逐局投影 {c['rows']}</footer></body></html>\n"])
    return ''.join(out).encode('utf8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,help='new directory; default verifies published report')
    opt = parser.parse_args()
    c,rows = compute()
    files = {'bounds.json':enc(c)+b'\n','episodes.csv':table(rows),'report.html':html(c)}
    directory = opt.out or HERE/'partial'
    if opt.out:
        directory.mkdir(exist_ok=False)
        for k,b in files.items():
            host_file = directory/k
            with host_file.open('xb') as dst:
                dst.write(b)
    else:
        need({path.name for path in directory.iterdir()}==set(files),'extra or missing artifacts')
        for k,b in files.items():
            need((directory/k).read_bytes().replace(b'\r\n',b'\n')==b,'changed '+k)
    print('report',pin(c),'tail',c['tail'],'prefix',c['prefix'])
    print(c['strict'])


if __name__=='__main__':
    main()
