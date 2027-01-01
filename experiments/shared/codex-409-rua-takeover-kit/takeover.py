"""Trusted-side one-shot supervisory choice kit. No model, simulator or network imports."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE if (HERE/'vla_diag_rua_contact_decision.py').is_file() else HERE.parents[2]/'scripts'))
import vla_diag_rua_contact_decision as q
from vla_diag_rua_contact_decision import need, pin

LIMIT = 120_000_000_000
SIZE = 256*256*3


def sha(data):
    return sha256(data).hexdigest()


def valid(x):
    return type(x) is str and len(x)==64 and all(c in '0123456789abcdef' for c in x)


def enc(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')


def read(p):
    def unique(items):
        obj = dict(items)
        need(len(items)==len(obj),'repeated field')
        return obj
    return json.loads(Path(p).read_bytes(),object_pairs_hook=unique)


def save(p,obj):
    with Path(p).open('xb') as out:
        out.write(enc(obj)+b'\n')


def cases(panel,anchor):
    need(valid(anchor) and pin(panel)==anchor and panel['version']==q.VERSION and
         valid(panel['plan']) and valid(panel['example']) and valid(panel['answers']) and valid(panel['archived']), 'different panel')
    rows = panel['rows']
    index = {r['observation']['packets'][1]:r for r in rows}
    request = {(r['pair'],r['side'],r['condition']) for r in rows}
    starts = {r['pair'] for r in rows}
    need(starts and len(rows)==len(index)==len(request)==4*len(starts) and
         request=={(p,s,c) for p in starts for s in (0,1) for c in q.CONDITIONS},'unmatched branch')
    lookup = {}
    for k,r in index.items():
        obs = r['observation']
        need(valid(k) and len(obs['images'])==3 and all(map(valid,obs['images'])), 'bad frame set')
        for v in q.VIEWS:
            for m in q.MAPS:
                text = q.prompt(r['instruction'],v,m,obs['dx_um'])
                header = enc(dict(prompt=text,frames=obs['images']))+b'\n'
                lookup[sha(header)] = (k,v,m,header)
    order = sorted(lookup,key=lambda h:pin([q.VERSION,h]))
    need(len(lookup)==4*len(rows)==len(panel['packets'])==len(set(panel['packets'])) and
         all(map(valid,panel['packets'])), 'wrong packet roster')
    return list(zip(panel['packets'],[lookup[h] for h in order],strict=True))


def register(panel,anchor,actor):
    need(valid(actor) and actor!=panel['archived'],'fresh immutable participant ID required')
    return dict(actor=actor,anchor=anchor,plan=panel['plan'],
                keys=[pin([q.VERSION,actor,p]) for p,_ in cases(panel,anchor)])


def outcomes(rows,actions):
    report = {}
    for cond in q.CONDITIONS:
        subset = [(r,b) for r,b in zip(rows,actions,strict=True) if r['condition']==cond]
        paid = [r['retry' if b else 'keep'] for r,b in subset]
        pairs = Counter(r['pair'] for (r,b),s in zip(subset,paid,strict=True) if s['strict'])
        can_save = [b for r,b in subset if not r['keep']['strict'] and r['retry']['strict']]
        can_lose = [b for r,b in subset if r['keep']['strict'] and not r['retry']['strict']]
        report[cond] = dict(n=len(paid),starts=len(paid)//2,both=sum(n==2 for n in pairs.values()),
            takeover=sum(b for r,b in subset),rescue=[sum(can_save),len(can_save)] if can_save else None,
            damage=[sum(can_lose),len(can_lose)] if can_lose else None,
            **{k:sum(s[k] for s in paid) for k in ('strict','low_impact','opposite','ever_lost','lost_at_end','protected')})
    return report


def receipts(doc):
    return pin(sorted(pin(x) for x in doc['records']))


def score(panel,anchor,doc,actor,seal,commitment=None):
    sample = actor==panel['archived']
    need(valid(actor) and set(doc)=={'actor','panel','records'} and type(doc['records']) is list and
         doc['actor']==actor and doc['panel']==panel['plan'] and pin(doc)==seal, 'bad seal or participant')
    if sample:
        need(commitment is None and seal==panel['example'],'archived ledger differs')
    else:
        need(pin(register(panel,anchor,actor))==commitment,'bad registration')
    need((receipts(doc)==panel['answers'])==sample, 'copied example or changed archive')
    index = dict(cases(panel,anchor))
    answers,elapsed = {},[]
    for r in doc['records']:
        need(set(r)=={'packet','value','wait_ns'} and r['packet'] in index and type(r['value']) is bool
             and type(r['wait_ns']) is int and 0<r['wait_ns']<LIMIT,'invalid answer, duplicate or timeout')
        key,v,m,_ = index.pop(r['packet'])
        answers[key,v,m] = r['value']
        elapsed.append(r['wait_ns'])
    need(not index,'missing answer')
    elapsed.sort()
    n = len(elapsed)
    card = q.compare(panel['rows'],answers,outcomes)
    detail = []
    for r in panel['rows']:
        k = r['observation']['packets'][1]
        detail.append(dict(pair=r['pair'],side=r['side'],condition=r['condition'],
            abs_um=abs(r['observation']['dx_um']),keep=r['keep']['strict'],retry=r['retry']['strict'],
            actions={v:[q.decode(answers[k,v,m],m) for m in q.MAPS] for v in q.VIEWS}))
    return dict(actor=actor,panel=doc['panel'],seal=seal,card=card,detail=detail,
                wait=dict(n=n,sum_ns=sum(elapsed),p50_ns=elapsed[(n-1)//2],p95_ns=elapsed[(95*n+99)//100-1],
                          max_ns=elapsed[-1]),physical_rollouts=0,online_pace=None,certified=False)


def run(panel,anchor,actor,commitment,store,load_frames,exchange,clock=perf_counter_ns):
    """One single-use transaction per participant. External isolation and hard deadline required."""
    root = Path(store).resolve(strict=True)
    reserve = register(panel,anchor,actor)
    need(not root.is_relative_to(HERE) and root.is_dir() and pin(reserve)==commitment,
         'need persistent external store and original registration')
    def guard():
        need(not (root/'STOP').exists(),'operator stop')
    guard()
    frozen = {}
    packets = []
    for p,(k,v,m,header) in cases(panel,anchor):
        if k not in frozen:
            frames = tuple(load_frames(k))
            need(len(frames)==3 and all(type(f) is bytes and len(f)==SIZE for f in frames), 'wrong RGB bytes')
            frozen[k] = frames
        frames = frozen[k]
        need(list(map(sha,frames))==json.loads(header)['frames'] and sha(header+b''.join(frames))==p,'pixel drift')
        packets.append((p,header,k))
    guard()
    lane = root/pin([q.VERSION,actor])
    lane.mkdir()
    save(lane/'registration.json',reserve)
    records = []
    for key,(p,header,k) in zip(reserve['keys'],packets,strict=True):
        guard()
        unit = lane/key
        unit.mkdir()
        save(unit/'issued.json',dict(input=p,key=key))
        raw = header+b''.join(frozen[k])
        start = clock()
        response = exchange(raw,120)
        ns = clock()-start
        need(type(response) is bytes and len(response)<=128 and type(ns) is int and 0<ns<LIMIT,'oversize or late')
        with (unit/'reply.bin').open('xb') as out:
            out.write(response)
        value = next((v for v in (True,False) if response in (enc({'feedback':v}),enc({'feedback':v})+b'\n')),None)
        need(value is not None,'expected one canonical tool response')
        r = dict(packet=p,value=value,wait_ns=ns)
        save(unit/'receipt.json',r)
        records.append(r)
    ledger = dict(actor=actor,panel=panel['plan'],records=records)
    seal = pin(ledger)
    score(panel,anchor,ledger,actor,seal,commitment)
    save(lane/'ledger.json',ledger)
    return lane/'ledger.json',seal


def html(result):
    from html import escape
    card = result['card']
    n = card['decisions']
    requests = card['requests']
    views = card['views']
    wait = result['wait']
    label = {'rgb':'三帧视觉','rgb_dx':'同图 + 末端进深变化'}
    def count(x):
        return '无机会' if x is None else f'{x[0]} / {x[1]}'
    def panel(v):
        d = views[v]
        return f'''<article><h2>{label[v]}</h2>
          <div class="large">{d['robust_selective']}<small> / {requests} 条指令</small></div>
          <p>正常时继续、受扰时接管，且两套工具编码下都选对。</p>
          <div class="bar" aria-hidden="true"><span style="width:{100*d['robust_selective']/requests:.4f}%"></span></div>
          <p>逐条件换码仍正确 <b>{d['robust_correct']} / {n}</b><br>
          换码仍选错 <b>{d['stable_wrong']}</b> · 一直返回 true <b>{d['fixed_true']}</b> · 一直返回 false <b>{d['fixed_false']}</b></p></article>'''
    def score_row(v,m):
        row = views[v]['scores'][m]
        a,b = (row['physical'][c] for c in q.CONDITIONS)
        return f'''<tr><td>{label[v]}</td><td>{m.split('_')[0]}</td>
        <td>{a['takeover']} / {a['n']}</td><td>{b['n']-b['takeover']} / {b['n']}</td>
        <td>{count(b['rescue'])}</td><td>{count(a['damage'])}</td>
        <td>{a['strict']} / {a['n']}</td><td>{b['strict']} / {b['n']}</td>
        <td>{row['selective']} / {requests}</td></tr>'''
    def detail(row):
        def action(v):
            return ' · '.join('重推' if b else '继续' for b in row['actions'][v])
        def grade(k):
            return '过' if row[k] else '未过'
        return f'''<tr><td>{escape(str(row['pair']))} / {int(row['side'])}</td>
          <td>{'正常' if row['condition']=='clean' else '受扰'}</td><td>{row['abs_um']/1000:.3f}</td>
          <td>{grade('keep')} · {grade('retry')}</td><td>{action('rgb')}</td><td>{action('rgb_dx')}</td></tr>'''
    overlap = card['robust_overlap']
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>RUA 接管诊断卡</title>
<style>
*{{box-sizing:border-box}}body{{background:#f3f5f6;color:#172b40;font:16px/1.65 system-ui,'Microsoft YaHei',sans-serif;margin:0}}
main{{max-width:1190px;margin:auto;padding:3vw}}header{{border-top:5px solid #1d415a;padding-top:18px}}
mark{{background:#e1f0ee;color:#125d5b;padding:4px 8px;font-size:14px}}h1{{font-size:clamp(26px,4vw,39px);line-height:1.28;margin:20px 0 12px}}
h2{{font-size:20px;margin:1.6em 0 .6em}}p{{margin:.6em 0;color:#41576b}}b{{color:#203849}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr));gap:18px;margin:23px 0}}
article{{background:white;border:1px solid #cedae3;padding:20px 24px;border-radius:12px}}article h2{{margin:0}}
.large{{font-size:47px;font-weight:680;line-height:1.5;color:#086558}}small{{font-size:16px;color:#49606d;font-weight:400}}
.bar{{background:#e4e9ef;height:8px;margin:15px 0}}.bar span{{display:block;height:100%;background:#0b806f}}
.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;background:white;white-space:nowrap;font-variant-numeric:tabular-nums}}
th,td{{text-align:right;border-bottom:1px solid #d9e2e7;font-size:14px;padding:11px 10px}}th:first-child,td:first-child{{text-align:left}}
th{{background:#1d415a;color:white}}summary{{cursor:pointer;font-weight:bold;padding:1em 0}}footer{{border-top:1px solid #bccbd7;
margin-top:24px;padding:18px 0;color:#516775;font-size:13px;overflow-wrap:anywhere}}@media print{{main{{padding:0}}.scroll{{overflow:visible}}td,th{{font-size:10px;padding:5px}}}}
</style><main><header><mark>VLA-Diag　/　RUA　·　单次交权选择</mark>
<h1>小脑停滞时会接管，正常时能放手吗？</h1>
<p>{requests} 条指令 × 正常与受扰 × 两种观测 × 两套工具编码。比较的是 {wait['n']} 次选择，不是 {wait['n']} 个任务。
第 160 拍后只剩 120 拍。提前接管会重推之前的 40 拍，但不增加时间。</p></header>
<div class="grid">{''.join(panel(v) for v in q.VIEWS)}</div>
<p>在相同的 {n} 个条件下，换码仍正确：两版都对 {overlap['both']}，只有视觉版对 {overlap['only_rgb']}，
只有加本体版对 {overlap['only_rgb_dx']}，两版都未达标 {overlap['neither']}。true 总在第一行，不能分开编码与行序偏好。</p>
<h2>选择代价　/　用已执行的两条后续判断</h2><div class="scroll"><table>
<tr><th>观测</th><th>重推编码</th><th>正常误接管</th><th>受扰漏接管</th><th>救回 / 可救</th><th>改坏 / 可避免</th><th>正常严格</th><th>受扰严格</th><th>两条件选对</th></tr>
{''.join(score_row(v,m) for v in q.VIEWS for m in q.MAPS)}</table></div>
<p>可救：继续失败、重推成功。可避免：继续成功、重推失败。两种动作都失败的题仍计入严格成功率，但不计入可救分母。
两个编码下的结果不是独立重复实验，不能挑选更高一列当作主成绩。</p>
<h2>决策等待　/　不等于闭环节拍</h2><p>逐题往返 P50 {wait['p50_ns']/1e9:.3f} 秒 · P95 {wait['p95_ns']/1e9:.3f} 秒 · 累计 {wait['sum_ns']/1e9:.2f} 秒。
真实测量的是选择时的等待。严格判据来自原先的实测轨迹；没有将本次等待重新放入仿真。</p>
<details><summary>查看全部 {n} 个决策点</summary><p>分支列为继续、重推的严格判定。模型两列依次为 true 表示重推、false 表示重推时的实际选择。</p>
<div class="scroll"><table><tr><th>起点 / 指令侧</th><th>条件</th><th>进深变化 mm</th><th>继续 · 重推</th><th>视觉</th><th>视觉 + 本体</th></tr>
{''.join(detail(r) for r in result['detail'])}</table></div></details>
<footer>单工作面、固定技能、一次工具选择。仅凭自签账本不能认证真实执行。<br>参与者 {escape(result['actor'])}<br>收件 {escape(result['seal'])}</footer></main></html>'''


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pin',required=True)
    cli.add_argument('--html',type=Path)
    cmd = cli.add_subparsers(dest='cmd',required=True)
    cmd.add_parser('example')
    reg = cmd.add_parser('register')
    reg.add_argument('actor')
    s = cmd.add_parser('score')
    s.add_argument('ledger',type=Path)
    for k in ('actor','commitment','seal'):
        s.add_argument('--'+k,required=True)
    a = cli.parse_args()
    p = read(HERE/'panel.json')
    if a.cmd=='register':
        reservation = register(p,a.pin,a.actor)
        print(enc(dict(actor=a.actor,calls=len(reservation['keys']),commitment=pin(reservation))).decode())
        return
    if a.cmd=='example':
        report = score(p,a.pin,read(HERE/'example.json'),p['archived'],p['example'])
    else:
        report = score(p,a.pin,read(a.ledger),a.actor,a.seal,a.commitment)
    if a.html:
        with a.html.open('xb') as out:
            out.write(html(report).encode('utf8'))
    print(enc(report).decode())


if __name__=='__main__':
    main()
