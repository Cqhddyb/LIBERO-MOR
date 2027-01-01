"""Rebuild a one-policy Atlas RUA report from complete independent receipts. No execution."""
import argparse
from collections import Counter
import csv
from html import escape
from io import StringIO
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_atlas_process_coverage as atlas
import vla_diag_rua as rua
import vla_diag_rua_block_wait as waits
import vla_diag_rua_cross_judge as cross
import vla_diag_rua_criteria as process
from vla_diag_pair_host import SHARED, canonical, digest, need, read

WAIT_CARD = '3024c8d5e4cf6f4299d58ec66d89147d0dfb2fd748ec803ac084f029361ac4cf'
LABEL = {'order':'先后顺序','mover':'移动物','reference':'参照物','count':'对象与次数'}
GOAL = {'strict':'本题完成','other_only':'仅别题完成','absent':'组内未出现'}


def read_batch(plan, pin, evidence, seal):
    file = Path(evidence)
    doc = rua.contacts.ref.read(file) if file.suffix == '.gz' else read(file)
    return read(Path(plan)), pin, doc, seal


def example(archive=None,*,explain=False):
    """The live binding is private to the shipped example, never inferred from a submitted wait."""
    sys.path.insert(0, str(waits.LIVE))
    import live413
    with rua.archive402(archive) as path:
        data = live413.locked(path)
    original, batches, calls = [], [], []
    for phase, seal in zip(waits.PHASES, waits.LIVE_SEALS, strict=True):
        original.extend(live413.check(data,phase)['rows'])
        arm = waits.original(waits.LIVE,phase,seal)['stall']
        plan = data[1]['batches'][phase]['stall']['plan']
        ev = arm['evidence']
        batches.append((plan,digest(plan),ev,digest(ev)))
        calls.append([t['wait_ns'] for t in arm['turns']])
    need(digest(live413.summarize(original)) == rua.LIVE_REPORT, 'source 413 has changed')
    ref = read(SHARED/'codex-424-rua-block-wait/card.json')
    need(digest(ref) == WAIT_CARD, 'source 424 has changed')
    return assemble(data[0],batches,(calls,ref['panels']['stall']),explain=explain)


def counts(rows):
    groups = {}
    for r in rows:
        groups.setdefault(r['group'],[]).append(r['strict'])
    return dict(requests=len(rows),groups=len(groups),any_in_group=sum(map(any,groups.values())),
                all_in_group=sum(map(all,groups.values())),
                **{k:sum(r[k] for r in rows) for k in ('strict','nominal20','relaxed','over_count')})


def classify(r, grade, completed, mode, batch, trace, timing):
    j, ok = r['side'], grade['strict']
    need(ok == timing['strict'] == (completed[j] == j) and (not ok or grade[mode]), 'grade mismatch')
    grants = trace['grants']
    active = sum(g['physical_can_act'] for g in grants)
    camera = trace['camera']
    return dict(group=r['start'],side=j,batch=batch,axis=r['axis'],surface=r['surface'],
                meaning=' > '.join(':'.join(map(str,m)) for m in atlas.meaning(r)),
                nominal20=grade['nominal20'],relaxed=grade[mode],completed=completed[j],
                goal='strict' if ok else 'other_only' if j in completed else 'absent',
                returned=len(grants),actionable=active,redelegated=active-timing['switches'],
                exhausted=len(grants)-active,reads=camera['requests'],hits=camera['hits'],
                ticks=timing['sim_ns']//waits.TICK,**timing)


def assemble(cat, batches, live=None, *, explain=False):
    need(batches,'no submissions')
    panel = rua.route(*batches[0][:2])
    actor = batches[0][0]['actor']
    contact = panel == 'contacts'
    mode = 'inclusive' if contact else 'low_impact'
    published = atlas.expand(panel,cat)
    index = {r['request']:r for r in published}
    resets = {s['id']:s['screen']['start'] for s in cat['starts']}
    combined, blocks, rows, sources = [], [], [], []
    used, transport, check = set(), Counter(), Counter()
    calls = live[0] if live else [None]*len(batches)
    for i, (pack, model) in enumerate(zip(batches,calls,strict=True),1):
        plan, pin, ev, seal = pack
        need(rua.route(plan,pin)==panel and digest(plan['actor'])==digest(actor),'mixed actor or protocol')
        need(used.isdisjoint(plan['ids']),'repeated reset')
        used.update(plan['ids'])
        result = rua.HOSTS[panel].verify(cat,*pack)
        base = rua.summary(panel,result,ev)
        rejudged = cross.verified(cat,panel,*pack)
        timed = waits.batch(cat,*pack,model_calls=model)
        need(base['report_sha256']==timed['native']==rejudged['native'],'reader disagreement')
        combined.append(rejudged)
        blocks.append(timed)
        sources.append(dict(batch=i,pin=pin,seal=seal,native=timed['native'],groups=plan['ids']))
        transport.update(base['transport'])
        c = base['outcomes']
        check.update(strict=c['strict'],relaxed=c[mode],all_in_group=c['all_in_group'][0],groups=c['all_in_group'][1])
        native = result['rows'] if contact else result['report']['rows']
        records = ev['records'] if contact else ev['ledger']['records']
        for t, row, trace, rec in zip(timed['rows'],native,ev['traces'],records,strict=True):
            item = index[t['request']]
            axis = 'contacts' if contact else item['axis']
            completed = rejudged['groups'][axis][item['start']]
            grade = row['grade'] if contact else row['assigned']
            detail = classify(item,grade,completed,mode,i,trace,t)
            if explain:
                detail['criteria'] = process.criteria(item,resets[item['start']],rec,grade)
            rows.append(detail)
    axes = cross.combine(combined)['axes']
    time = waits.combine(blocks)
    if live:
        need(canonical(time)==canonical(live[1]),'source 424 stall panel mismatch')
    verdicts = {r['request']:r['strict'] for r in rows}
    subset = [index[r] for r in verdicts]
    measured = atlas.coverage(subset,verdicts)
    summary = counts(rows)
    goals = {k:sum(r['goal']==k for r in rows) for k in GOAL}
    need(used=={r['group'] for r in rows} and len(rows)==len(verdicts)==transport['replays'] and
         all(summary[k]==n for k,n in check.items()) and
         all(summary[k]==n for k,n in measured['outcomes']['all'].items()) and
         all(goals[k]==sum(a[k] for a in axes.values()) for k in goals),'denominator mismatch')
    transport.update(redelegated=transport['actionable']-transport['switch_to_direct'],
                     exhausted=transport['returned']-transport['actionable'])
    need(all(transport[k]==sum(r[k] for r in rows) for k in
             ('ticks','hits','reads','returned','redelegated','exhausted','actionable')),'trace mismatch')
    matrix = {k:sum((r['strict'],r['nominal20'])==pair for r in rows) for k,pair in
              [('both',(True,True)),('strict_only',(True,False)),('nominal_only',(False,True)),('neither',(False,False))]}
    def split(key):
        return {name:counts([r for r in rows if r[key]==name]) for name in sorted({r[key] for r in rows})}
    kind = 'live413_stall' if live else 'transport_fixture' if actor['upper']==rua.PROBE else 'submitted'
    card = dict(schema='atlas-rua-report-v1',panel=panel,actor=digest(actor),source=kind,batches=sources,
                catalog=digest(cat),clock='lockstep',certified=False,pace_score=None,new_executions=0,
                hybrid=actor['skill'] is not None,chunk=actor['chunk'],relaxed_rule=mode,
                available=atlas.coverage(published),submitted=measured,summary=summary,goal=goals,
                strict_vs_nominal=matrix,by_axis=split('axis'),by_surface=split('surface'),transport=dict(transport),
                timing=time['totals'],rows=rows)
    if explain:
        card.update(schema='atlas-rua-report-v2',criterion_breakdown=process.summarize(rows))
    return card


def request_csv(card):
    out = StringIO(newline='')
    def flatten(row):
        data = {k:v for k,v in row.items() if k not in ('model','arbitrary_allocation_bounds','over_blocks')}
        data.update(over_blocks=';'.join(map(str,row['over_blocks'])),
                    measured_model_ns=row['model']['inside_upper_ns'] if row['model'] else None)
        if 'criteria' in row:
            flags = data.pop('criteria')
            data['failed_checks'] = ';'.join(process.failures(flags))
            data['not_applicable'] = ';'.join(sorted(k for k,v in flags.items() if v is None))
        return data
    rows = list(map(flatten,card['rows']))
    fields = ('group,side,batch,axis,surface,meaning,nominal20,relaxed,completed,goal,returned,actionable,'
              'redelegated,exhausted,reads,hits,ticks,request,strict,wall_ns,sim_ns,wait_ns,camera_ns,other_ns,'
              'upper_ns,skill_ns,block_span_ns,blocks,over_count,first_over,peak_block,peak_wait_ns,excess_ns,'
              'switches,over_at_switch,over_when_delegated,over_at_other_direct,over_blocks,measured_model_ns')
    if 'criterion_breakdown' in card:
        fields += ',failed_checks,not_applicable'
    need(all(set(row)==set(fields.split(',')) for row in rows),'unexpected CSV fields')
    writer = csv.DictWriter(out,fieldnames=fields.split(','),lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def table(head, rows):
    titles = ''.join('<th scope="col">'+escape(h)+'</th>' for h in head)
    body = ''.join('<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in line)+'</tr>' for line in rows)
    return f'<div class="scroll" tabindex="0"><table><thead><tr>{titles}</tr></thead><tbody>{body}</tbody></table></div>'


def explain_html(card):
    if 'criterion_breakdown' not in card:
        return ''
    by = []
    for axis,summary in card['criterion_breakdown'].items():
        for k,v in summary['by_criterion'].items():
            count = f"{v['failed']} / {v['applicable']}" if v['applicable'] else '不适用'
            by.append((LABEL[axis],process.LABELS[k],count))
    legend = table(['变化维度','严格要求','未过 / 适用'],by)
    issues = [(f"{r['group']} · {r['side']}",'、'.join(process.LABELS[k] for k in process.failures(r['criteria'])))
              for r in card['rows'] if not r['strict']]
    detail = table(['组 · 侧','本题未满足的要求'],issues) if issues else '<p>全部测得的指令均严格通过。</p>'
    return ('<section><h2>严格判据拆分</h2><p>同一题可有多项未过，不能把它们相加。这些是物理记录，不是单一病因。'
            '没有触碰时不评指端持续时长，第一项未稳定时不评其后失守。</p>'+legend+detail+'</section>')


def html(card):
    s, tr, t = card['summary'], card['transport'], card['timing']
    n, g = s['requests'], s['groups']
    a, b = card['available']['all'], card['submitted']['all']
    goals, matrix = card['goal'], card['strict_vs_nominal']
    blind = card['submitted']['outcomes']['identical_except_instruction']
    source = {'transport_fixture':'固定传输对照 · 仅检查接口，不是模型分数。',
              'submitted':'外部提交 · 只复核所交材料。无法证明模型身份、仿真来源或未提交的批次数。',
              'live413_stall':'在环示例 413 · Qwen3-VL-8B-Instruct 每局只判断一次进度。技能在第 121–160 拍受阻。'}[card['source']]
    rule = ('限次轻擦 · 其余约束仍须满足' if card['panel']=='contacts' else '低影响 · 不免除对齐与过程要求')
    title = '成对推移' if card['panel']=='pairs' else '四联触碰'
    control = '可委托' if card['hybrid'] else '仅直控'
    def sec(k):
        return f'{k/1e9:.3f}'
    def kpi(name, x, total, detail):
        return (f'<div><span>{name}</span><strong>{x}<small> / {total}</small></strong>'
                f'<meter min="0" max="{total}" value="{x}"></meter><p>{detail}</p></div>')
    main = ''.join([kpi('逐题严格成功',s['strict'],n,f"{100*s['strict']/n:.1f}% · 每条指令一局"),
                    kpi('整组严格成功',s['all_in_group'],g,f"至少一题成功：{s['any_in_group']} / {g} 组"),
                    kpi('已测操作语义',b['meanings'],a['meanings'],f"覆盖 {g} / {a['starts']} 个起点"),
                    kpi('有长等待的局',t['any_over'],n,f"{t['over_count']} / {t['blocks']} 个块超过模拟时长")])
    only = ('本次未测这类组，不记零分。' if not blind else
            f"{blind['all_in_group']} / {blind['groups']} 组全对，{blind['any_in_group']} 组至少对一题。")
    timing = ('无独立模型往返记录。' if t['model'] is None else
              f"上层内含模型往返 {sec(t['model']['inside_upper_ns'])} 秒，不另加。")
    cut = table(['切片','严格 / 题','整组 / 组','名义','宽松','长等待块'],
                [(LABEL.get(k,k),f"{v['strict']} / {v['requests']}",f"{v['all_in_group']} / {v['groups']}",
                  v['nominal20'],v['relaxed'],v['over_count']) for axis in ('by_axis','by_surface')
                 for k,v in card[axis].items()])
    by_request = table(['组 · 侧','工作面','本题要求','名义','宽松','交还 → 直写','墙钟 / 模拟 (s)','等待 (s)','最慢块 · 秒','超窗块号'],
                       [(f"{r['group']} · {r['side']}",r['surface'],GOAL[r['goal']],
                         '过' if r['nominal20'] else '否','过' if r['relaxed'] else '否',
                         f"{r['returned']} → {r['switches']}",f"{sec(r['wall_ns'])} / {sec(r['sim_ns'])}",
                         sec(r['wait_ns']),f"#{r['peak_block']} · {sec(r['peak_wait_ns'])}",
                         ' '.join(map(str,r['over_blocks'])) or '无') for r in card['rows']])
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>RUA 诊断卡 · {title}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f3f6f5;color:#142f3e;font:15px/1.6 system-ui,"Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}}
main{{max-width:1180px;margin:auto;padding:30px 3%}}header{{background:#123445;color:#fff;padding:26px 30px;border-radius:15px}}
header p{{color:#d5e5e9}}h1,h2,p{{margin:0}}h1{{margin:6px 0;font-size:30px;line-height:1.4}}h2{{font-size:18px;margin-bottom:10px}}
header span{{font:bold 13px monospace;letter-spacing:2px;color:#84e3ca}}p,small{{color:#486372}}p{{margin:6px 0}}b{{color:#036c63}}
.grid{{display:grid;gap:14px;margin:14px 0;grid-template-columns:1fr 1fr}}.numbers{{grid-template-columns:repeat(4,1fr)}}
.grid>div,section{{border:1px solid #dce5e5;border-radius:13px;background:white;padding:18px;min-width:0}}
.numbers strong{{display:block;font-size:32px;line-height:1.25;margin:6px 0}}small{{font-size:17px;font-weight:500}}
.numbers p,footer{{font-size:13px}}meter{{width:100%;height:11px;display:block;accent-color:#03786c}}
meter::-webkit-meter-optimum-value{{background:#078575}}.numbers div:last-child meter::-webkit-meter-optimum-value{{background:#c06b2d}}
.scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-size:14px;white-space:nowrap}}th,td{{padding:9px 8px;text-align:right;border-bottom:1px solid #e0e8e9}}
tr>:first-child{{text-align:left}}th{{background:#edf5f4;color:#284758}}tr:hover{{background:#f8fafa}}section{{margin:14px 0}}footer{{overflow-wrap:anywhere;color:#47616c}}
@media(max-width:850px){{.numbers{{grid-template-columns:1fr 1fr}}.grid:not(.numbers){{grid-template-columns:1fr}}}}
@media(max-width:530px){{main{{padding:12px}}.grid{{gap:8px}}.grid>div,section,header{{padding:13px}}h1{{font-size:23px}}.numbers strong{{font-size:27px}}}}
@media print{{main{{max-width:none;padding:0}}.scroll{{overflow:visible}}table{{font-size:9px}}th,td{{white-space:normal;padding:3px}}header{{color:#123445}}header p{{color:inherit}}tr,.grid>div{{break-inside:avoid}}}}
</style></head><body><main>
<header><span>VLA-DIAG &nbsp; / &nbsp; RUA</span><h1>{title} · 过程诊断卡</h1>
<p>{source}</p><p>{control}　/　20 Hz 锁步　/　{len(card['batches'])} 批　/　{tr['replays']} 局回放凭据　/　非实时 Pace 评分</p></header>
<div class="grid numbers">{main}</div>
<div class="grid"><div><h2>01　末窗达标，过程也对吗？</h2>
<p>严格与名义均过 <b>{matrix['both']}</b>，仅严格 {matrix['strict_only']}，仅名义 <b>{matrix['nominal_only']}</b>，均未过 {matrix['neither']}。</p>
<p>名义看末 20 拍任务谓词。宽松计 {s['relaxed']} / {n}，含严格通过；{rule}。</p></div>
<div><h2>02　失败要求在同组出现过吗？</h2>
<p>本题完成 <b>{goals['strict']}</b>，仅在别题轨迹完成 <b>{goals['other_only']}</b>，整组没出现 <b>{goals['absent']}</b>。重判不证明换指令能救回。</p>
<p>仅语言不同、终点相同的组：{only}</p></div></div>
<section><h2>03　逐块等待与整局用时</h2>
<p>整局墙钟不超过模拟时长的 {t['within_sim']} 局中，<b>{t['within_and_over']} 局仍有长等待</b>，其中 {t['strict_within_and_over']} 局严格成功。最慢一次 {sec(t['peak_wait_ns'])} 秒。</p>
<p>长等待指工作端阻塞往返超过每块 {card['chunk']} 拍（{card['chunk']*50} ms）；不等于已丢动作。{timing}</p>
<p>合计墙钟 {sec(t['wall_ns'])} 秒，模拟 {sec(t['sim_ns'])} 秒，差值 {sec(tr['wall_minus_sim_ns'])} 秒。墙钟含上层 {sec(t['upper_ns'])}、技能 {sec(t['skill_ns'])}、相机 {sec(t['camera_ns'])}、其余 {sec(t['other_ns'])} 秒；不含初始化、复位或回放。</p></section>
<div class="grid"><div><h2>04　谁写入了动作？</h2>
<p>{tr['ticks']:,} 拍：上层直写 {tr['direct']} 块，技能写入 {tr['delegated']} 块。交还 {tr['returned']} 次，{tr['actionable']} 次还有余拍。</p>
<p>下一块直写 <b>{tr['switch_to_direct']}</b>，再次委托 {tr['redelegated']}，预算用完 {tr['exhausted']}。交还不等于挽救。</p></div>
<div><h2>05　相机是否重复采样？</h2>
<p>共 {tr['reads']:,} 次读取，其中 {tr['captures']:,} 次采样，<b>{tr['hits']:,}</b> 次同拍复用。</p>
<p>缓存命中不是提速幅度。锁步时等待不会自动扣除物理拍数。</p></div></div>
<section><h2>06　按指令变化和工作面分别看</h2>{cut}<p>同一题按两个维度分别计入，不相加。已测语义不表示训练时未见。</p></section>
{explain_html(card)}<section><h2>07　逐题复核</h2><p>侧号从 0 开始，块号从 1 开始。窄屏可横向滚动，完整精度见 CSV。</p>{by_request}</section>
<footer>仅核验所交批次，不认证模型身份。实测依据为原生裁判与回放收据，不采用模型自报。<br>JSON 内容摘要 · SHA-256　{digest(card)}</footer>
</main></body></html>'''


def publish(card, folder, verify=False):
    files = {'card.json':canonical(card),'requests.csv':request_csv(card).rstrip('\n'),'index.html':html(card)}
    if verify:
        need(folder.is_dir() and not folder.is_symlink() and {p.name for p in folder.iterdir()}==set(files),
             'not the exact three-file report')
    else:
        folder.mkdir(exist_ok=False)
    for name, value in files.items():
        expected = (value+'\n').encode('utf8')
        f = folder/name
        if verify:
            need(f.is_file() and not f.is_symlink() and f.read_bytes()==expected,'changed report: '+name)
        else:
            with f.open('xb') as out:
                out.write(expected)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    kind = cli.add_mutually_exclusive_group(required=True)
    kind.add_argument('--example',action='store_true')
    kind.add_argument('--batch',action='append',nargs=4,metavar=('PLAN','PIN','EVIDENCE','SEAL'))
    cli.add_argument('--pairs-zip',type=Path)
    cli.add_argument('--explain',action='store_true',help='include overlapping strict criteria and applicability')
    output = cli.add_mutually_exclusive_group(required=True)
    output.add_argument('--out',type=Path)
    output.add_argument('--verify',type=Path)
    args = cli.parse_args()
    if args.example:
        card = example(args.pairs_zip,explain=args.explain)
    else:
        batches = [read_batch(*pack) for pack in args.batch]
        cat = rua.catalog(rua.route(*batches[0][:2]),args.pairs_zip)
        card = assemble(cat,batches,explain=args.explain)
    publish(card,args.out or args.verify,args.verify is not None)
    print('Verified' if args.verify else 'Created',card['panel'],card['source'],canonical(card['summary']))
    print('Card SHA-256:',digest(card))


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,IndexError,OSError,AttributeError) as e:
        raise SystemExit(f'RUA report failed: {e}') from e
