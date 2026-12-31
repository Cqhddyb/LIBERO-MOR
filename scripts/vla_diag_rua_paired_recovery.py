"""Score the matched, given-order hand-back panel. Not a free-policy benchmark.

Run in the repository with Python 3.10+ and only the standard library. External
participants receive the prompt and three RGB images, never the host roster.
"""
import argparse
from copy import deepcopy
from collections import Counter
from csv import DictWriter
from functools import lru_cache
from io import StringIO
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT/'experiments/shared'
sys.path.insert(0, str(SHARED/'codex-394-rua-visual-return'))
import read394 as base
from read394 import encode, need, pin, read, valid

VERSION = 'paired-given-order-v1'
SMALL = '8292045dd97f200fd8299e49736f3f770dff7754f3311d41715b704060292a47'


@lru_cache(maxsize=2)
def archived(size):
    need(size in ('2b','8b'), 'unknown closed panel')
    if size == '2b':
        audit, expected = base, SMALL
    else:
        sys.path.insert(0,str(SHARED/'codex-399-rua-matched-visual-return'))
        import read399 as audit
        expected = 'f7c293d4d5e6b94f2b5559b1ba5cae98a5e74fcc78766418ea74b4a8ae40a3c4'
    docs = [audit.verify(p) for p in audit.PHASES]
    records = [r for doc in docs for r in doc['records']]
    jobs = sum(audit.plan()['phases'].values(), [])
    result = dict(inputs=list(map(pin,docs)), summary=audit.summarize(records,jobs))
    need(pin(result) == expected and encode(result) == encode(read(audit.HERE/'card.json')), 'changed source')
    items = [(job,record) for job,record in zip(jobs,records,strict=True) if 'given' in job['modes']]
    need(len(items) == 16 and all(j['selected'] == j['first'] for j,_ in items), 'not the given-order panel')
    return items, result['summary']['modes']['given']


@lru_cache(maxsize=1)
def panel():
    jobs = []
    for j,r in archived('2b')[0]:
        item = {k:j[k] for k in ('index','first','request','tool','slot','fault','flip','at','original','images','header')}
        jobs.append(dict(item,packet=r['turn']['packet']))
    need(len({j['packet'] for j in jobs}) == 16, 'reused input')
    return jobs


def registration(actor):
    need(valid(actor), 'need an independent actor digest')
    jobs = [dict(deepcopy(j),key=pin([VERSION,actor,j])) for j in panel()]
    return dict(version=VERSION,actor=actor,source=SMALL,jobs=jobs)


def project(record):
    """Drop model-specific token evidence only after source verification."""
    return dict(record, turn={k:record['turn'][k] for k in ('header','packet','value','wait_ns')})


def recount(job, record):
    r = {k:v for k,v in record.items() if k != 'turn'}
    turn = record['turn']
    i,j,slot,fault = (job[k] for k in ('index','first','slot','fault'))
    selected = turn['value']
    wait = turn['wait_ns']
    need(set(turn) == {'header','packet','value','wait_ns'} and type(selected) is bool and
         all(turn[k] == job[k] for k in ('header','packet')) and type(wait) is int and
         0 < wait < 120_000_000_000, 'invalid callback receipt or packet')
    _,data,controls,_ = base.sources()
    play,servo = [controls[i,j,base.arm(slot,fault,b)] for b in (False,True)]
    expected = servo if selected else play
    verdict = base.ref.recount(r,dict(job, arm=base.arm(slot,fault,selected)),data[i])['score']
    host,w = r['host'],r['wire']
    need(wait <= host['physical_ns'] and wait+host['camera_ns'] <= host['wall_ns'], 'clock mismatch')
    need(encode(r['motion']) == encode(dict(expected['motion'],key=job['key'])) and
         w['segments'] == expected['wire']['segments'] and r['state_blocks'] == expected['state_blocks'] and
         host['photos'] == expected['host']['photos'] and base.sdk.photos(host['photos'],slot) == job['images'],
         'motion, critical frames or physical trajectory changed')
    change = job['at'] if selected and fault is not None else None
    need(w['first_request_change'] == w['first_write_change_after'] == change and
         w['changed'] == ([] if fault is None else list(range(fault,job['at']))), 'unapproved command change')
    gaps = data[i]['screens'][j]['start']['gaps_um']
    a,b = (base.task.score(x['motion']['signals'],gaps,j)['strict'] for x in (play,servo))
    need(verdict['strict'] == (b if selected else a), 'wrong intervention outcome')
    return dict(index=i, first=j, slot=slot, at=job['at'], outage=fault is not None, feedback=selected,
                changed=change is not None, strict=verdict['strict'], nominal=verdict['nominal20'],
                released=verdict['released20'], playback=a, servo=b, wait_ns=wait, camera_ns=host['camera_ns'],
                wall_ns=host['wall_ns'],sim_ns=r['motion']['sim_us']*1000, other_ns=host['wall_ns']-wait-host['camera_ns'],
                reads=host['reads'], captures=host['captures'], returns=len(host['grants']), retired=len(host['retired']))


def pairs(rows):
    matched = {}
    for row in rows:
        cell = (row['index'],row['first'],row['slot'])
        arms = matched.setdefault(cell,{})
        need(row['outage'] not in arms,'duplicate condition')
        arms[row['outage']] = row
    expected = {(i,j,s) for i in (0,31) for j in (0,1) for s in (0,1)}
    need(set(matched) == expected and all(set(v) == {False,True} for v in matched.values()), 'partial pair')
    result = []
    for i,j,s in sorted(matched):
        a,b = (matched[i,j,s][k] for k in (False,True))
        kind = ('always_on' if b['feedback'] else 'inverted') if a['feedback'] else (
                'selective' if b['feedback'] else 'always_off')
        result.append(dict(index=i, first=j, slot=s, decision_at=b['at'], behavior=kind,
                           sham_switch=a['feedback'], outage_switch=b['feedback'], changed=b['changed'],
                           sham_strict=a['strict'], playback=b['playback'], servo=b['servo'], strict=b['strict'],
                           nominal=b['nominal'], released=b['released'], opportunity=not b['playback'] and b['servo'],
                           rescue=not b['playback'] and b['strict'], harmed=b['playback'] and not b['strict'],
                           sham_wait_ns=a['wait_ns'], outage_wait_ns=b['wait_ns']))
    return result


def rate(n,d):
    return dict(n=n,d=d,fraction=n/d if d else None)


def summary(items):
    counts = {k:sum(r[k] for r in items) for k in ('sham_switch','outage_switch','changed','sham_strict','playback',
              'servo','strict','nominal','released','opportunity','rescue','harmed')}
    kinds = Counter(r['behavior'] for r in items)
    return dict(n=len(items), **counts, missed=len(items)-counts['outage_switch'],
                behaviors={k:kinds[k] for k in ('selective','always_on','always_off','inverted')},
                rescue_rate=rate(counts['rescue'],counts['opportunity']),harm_rate=rate(counts['harmed'],counts['playback']))


def card(jobs, records, source, seal):
    need(type(records) is list and len(records) == len(jobs) == 16, 'need all sixteen positions')
    rows = [recount(j,r) for j,r in zip(jobs, records, strict=True)]
    items = pairs(rows)
    totals = {k:sum(r[k] for r in rows) for k in ('wall_ns','camera_ns','other_ns','sim_ns','wait_ns',
              'reads','captures','returns','retired')}
    need(totals['wall_ns'] == sum(totals[k] for k in ('camera_ns','other_ns','wait_ns')), 'unbalanced clock')
    return dict(version=VERSION, source=source, seal=seal, certified=False, new_rollouts=0,
                given_order=True, physical_records=len(rows), totals=totals, overall=summary(items),
                stages=[summary([r for r in items if r['slot'] == s]) for s in (0,1)], pairs=items,rows=rows)


def example(size):
    items, prior = archived(size)
    by_packet = {r['turn']['packet']:(j,r) for j,r in items}
    jobs,records = [],[]
    for template in panel():
        j,r = by_packet[template['packet']]
        need(all(j[k] == v for k,v in template.items() if k!='packet'), 'changed task or decision boundary')
        jobs.append(dict(template,key=j['key']))
        records.append(project(r))
    out = card(jobs,records,size,pin(records))
    s = out['overall']
    need(s['strict'] == prior['outage']['strict'] and s['sham_switch'] == prior['sham']['feedback'] and
         s['rescue'] == prior['outage']['rescued'] and s['opportunity'] == prior['outage']['rescuable'] and
         s['behaviors']['selective'] == prior['pairs']['both_correct'], 'source disagreement')
    return out


def score(ledger, actor, commitment, seal):
    reg = registration(actor)
    need(type(ledger) is dict and set(ledger) == {'registration','records'} and pin(reg) == commitment and
         encode(ledger['registration']) == encode(reg) and pin(ledger) == seal, 'registration or closure mismatch')
    # Exclude unchanged archived evidence relabeled with a different key. This is
    # a replay hygiene check, NOT proof of execution by an untrusted host.
    def evidence(r):
        return pin([r['turn'], r['host']['wall_ns'], r['replay_ns']])
    old = {evidence(project(r)) for size in ('2b','8b') for _,r in archived(size)[0]}
    need(not old.intersection(evidence(r) for r in ledger['records']), 'borrowed reference receipt')
    return card(reg['jobs'],ledger['records'],'external',seal)


def display(out):
    total,s = out['totals'],out['overall']
    def ratio(r):
        return f"{r['n']}/{r['d']}" if r['d'] else '无机会'
    def tile(title,value,note):
        return f'<article>{title}<b>{value}</b><small>{note}</small></article>'
    def count(x):
        return f'{x}/8'
    def sec(k):
        return f'{total[k]/1e9:.2f} 秒'
    names = {'2b':'Qwen3-VL-2B-Instruct','8b':'Qwen3-VL-8B-Instruct','external':'外部受测端'}
    labels = {'always_on':'两次都开','always_off':'两次都关','selective':'仅失速开','inverted':'仅正常开'}
    def mark(value):
        return '<span class="ok">通过</span>' if value else '<span class="fail">失败</span>'
    def pair(r):
        pos = ('AB','BA')[r['first']]
        verdict = ('救回' if r['rescue'] else '改坏' if r['harmed'] else '未救回' if r['opportunity'] else '本可完成')
        return (f"<tr><td>{r['index']} · {pos}</td><td>{r['slot']+1} / {r['decision_at']}</td>"
                f"<td>{labels[r['behavior']]}</td><td>{mark(r['playback'])}</td><td>{mark(r['servo'])}</td>"
                f"<td>{mark(r['strict'])}</td><td>{verdict}</td></tr>")
    tiles = ''.join([tile('失速后严格完成',count(s['strict']),f"继续原动作 {s['playback']}/8 · 反馈 {s['servo']}/8"),
                     tile('有机会时实际救回',ratio(s['rescue_rate']),'原动作失败，反馈能完成'),
                     tile('仅在失速时切换',count(s['behaviors']['selective']),'同条件正常时不切换'),
                     tile('无故障误触发',count(s['sham_switch']),f"失速时未触发 {s['missed']}/8")])
    stages = '；'.join(f"第{i}次交还后救回 {ratio(v['rescue_rate'])}" for i,v in enumerate(out['stages'],1))
    style = '''body{color:#152e39;background:#f4f6f2;margin:0;font:16px/1.6 system-ui,sans-serif}
main{max-width:1030px;margin:auto;padding:30px 5vw}h1,h2{line-height:1.3}h1{font-size:clamp(25px,4vw,38px)}
small,.meta{color:#506570}section{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(200px,1fr))}
article,aside{padding:18px;background:white;border-top:3px solid #187566}b{display:block;font-size:33px}
.ok,a{color:#09675a}.fail{color:#a33519}div{overflow:auto}table{background:white;width:100%;border-collapse:collapse;
white-space:nowrap;font-variant-numeric:tabular-nums}td,th{border-bottom:1px solid #d4dfdd;padding:10px 13px;text-align:left}
th{background:#143b49;color:white}code{font-size:12px;overflow-wrap:anywhere}aside{border-color:#ce8826;margin-top:22px}'''
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>交还后的视觉纠偏 · {names[out['source']]}</title><style>{style}</style><main>
<header class="meta">VLA-Diag　/　Hybrid　·　{names[out['source']]}　·　给定正确顺序</header>
<h1>控制权交还后，代理能否认出失速并救回任务？</h1>
<p>两个已知起点，每个起点两条相反指令、两个交还位置。每格对照正常执行与失速一秒，共 8 对、16 条物理记录。</p>
<section>{tiles}</section><h2>相同条件下，切换是否有用？</h2>
<p>{stages}。失速时触发 {s['outage_switch']} 次，实际改变后续动作 {s['changed']} 次，本可完成却被改坏 {ratio(s['harm_rate'])}。</p>
<div><table><thead><tr><th>起点 · 顺序</th><th>交还 / 决策拍</th><th>正常与失速</th><th>继续播放</th><th>反馈对照</th><th>实际完成</th><th>结果</th></tr></thead>
<tbody>{''.join(map(pair,out['pairs']))}</tbody></table></div>
<p class="meta">后三种完成情况均按失速后的原指令严格判定。正常时严格完成 {s['sham_strict']}/8。AB 与 BA 只换先后；决策拍从 0 开始。</p>
<h2>接口和预算</h2><p>实际交还 {total['returns']} 次，旧权限拒绝 {total['retired']} 次；读取相机 {total['reads']} 次，实际采集 {total['captures']} 次。</p>
<p>累计控制墙钟 {sec('wall_ns')} = 其中模型往返 {sec('wait_ns')} + 相机服务 {sec('camera_ns')} + 其余控制 {sec('other_ns')}。模拟 {sec('sim_ns')}。显示值四舍五入。</p>
<aside>只测试顺序已知时的恢复。决策等待计入墙钟，物理暂停；不是实时部署、完整自主成功率或新试次。复核公开记录不能认证外部执行身份。</aside>
<p><a href="pairs.csv">逐对 CSV</a>　<a href="card.json">完整 JSON</a></p><code>SHA-256 · {pin(out)}</code></main></html>\n'''


def files(out):
    stream = StringIO()
    writer = DictWriter(stream,fieldnames=list(out['pairs'][0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(out['pairs'])
    return {'pairs.csv':stream.getvalue().encode('utf8'), 'card.json':encode(out)+b'\n',
            'report.html':display(out).encode('utf8')}


def export(out,folder,verify=False):
    data = files(out)
    if verify:
        need({f.name for f in folder.iterdir()} == set(data), 'incomplete or extra files')
        for name,raw in data.items():
            p = folder/name
            need(p.is_file() and not p.is_symlink() and p.read_bytes().replace(b'\r\n',b'\n') == raw, 'report drift')
    else:
        folder.mkdir(exist_ok=False)
        for name,raw in data.items():
            with (folder/name).open('xb') as stream:
                stream.write(raw)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    kind = cli.add_mutually_exclusive_group(required=True)
    kind.add_argument('--example',choices=('2b','8b'))
    kind.add_argument('--register',action='store_true')
    kind.add_argument('--ledger',type=Path)
    for k in ('actor','commitment','seal'):
        cli.add_argument('--'+k)
    dst = cli.add_mutually_exclusive_group()
    dst.add_argument('--out',type=Path)
    dst.add_argument('--verify',type=Path)
    a = cli.parse_args()
    if a.register:
        need(not any((a.out,a.verify,a.commitment,a.seal)), 'register before collection')
        spec = registration(a.actor)
        print(encode(dict(registration=spec,commitment=pin(spec))).decode())
    else:
        if a.example:
            need(not any((a.actor,a.commitment,a.seal)), 'example cannot be submitted')
            out = example(a.example)
        else:
            out = score(read(a.ledger),a.actor,a.commitment,a.seal)
        if a.out or a.verify:
            export(out, a.out or a.verify, a.verify is not None)
        print(encode(dict(card=pin(out),overall=out['overall'],totals=out['totals'])).decode())
