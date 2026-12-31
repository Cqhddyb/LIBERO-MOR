"""Trusted-side portable evaluator for two visual order menus. Python 3.10+, no dependencies."""
import argparse
import json
from pathlib import Path
import sys
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import order
import vla_diag_rua_menu_pairs as paired
import wire379 as wire
from wire379 import enc, need, sha

VERSION = 'paired-menu-host-v1'
CATALOG = 'cdc13c0410b812ba58f82246ecc89308be07f108a93f6cef9312180b0c8415b8'
LIMIT = 120_000_000_000
VIEWS = ('agentview','robot0_eye_in_hand')


def pin(obj):
    return sha(enc(obj))


def save(path,obj):
    with path.open('xb') as stream:
        stream.write(enc(obj)+b'\n')


def cue(c):
    fn = paired.prompt if c['reverse'] else paired.order.prompt
    return fn(c['index'],c['first'])


def load(anchor):
    cat = order.load(CATALOG)
    panel = order.read(HERE/'panel.json')
    need(pin(panel)==anchor and panel['version']==VERSION and len(panel['cases'])==128 and
         [s['index'] for s in cat['starts']]==list(range(32)), 'incorrect panel pin or roster')
    keys = set()
    packets = set()
    for c in panel['cases']:
        i,j,b = c['index'],c['first'],c['reverse']
        need(type(b) is bool and order.valid(c['packet']),'unknown variant')
        binding = order.binding(cat,i,j)
        images = [binding['screen']['rgb'][v] for v in VIEWS]
        need(c['request']==binding['request'] and c['images']==images and
             sha(wire.header(cue(c),images))==c['header'],'wrong task, camera or wording')
        keys.add((i,j,b))
        packets.add(c['packet'])
    need(len(keys)==len(packets)==128,'duplicate presentation')
    example = order.read(HERE/'example-menu.json')
    need(pin(example)==panel['example'],'unverified example')
    return cat,panel,example


def registration(panel,actor):
    need(order.valid(actor) and actor!=panel['archived_actor'],'external actor commitment required')
    cases = sorted(panel['cases'],key=lambda c:pin([VERSION,c['header']]))
    return dict(version=VERSION,panel=pin(panel),actor=actor,
                keys=[pin([actor,VERSION,c['packet']]) for c in cases]),cases


def summary(rows,cases,cat):
    answers = [{},{}]
    times = [[],[]]
    for r,c in zip(rows,cases,strict=True):
        k = int(c['reverse'])
        need(set(r)=={'header','packet','value','wait_ns'} and
             r['header']==c['header'] and r['packet']==c['packet'] and
             type(r['wait_ns']) is int and 0<r['wait_ns']<LIMIT and r['value'] in ('near','far'),
             'wrong input, answer or timeout')
        answers[k][c['request']] = r['value']
        times[k].append(r['wait_ns'])
    gaps = {s['index']:s['screen']['start']['gaps_um'] for s in cat['starts']}
    card,events = paired.score(gaps,*answers)
    def clocks(ts):
        ts = sorted(ts)
        return dict(n=len(ts),sum_ns=sum(ts),p50_ns=ts[(len(ts)-1)//2],p95_ns=ts[(95*len(ts)-1)//100])
    return dict(card=card,decisions=events,wait_ns=dict(original=clocks(times[0]),reverse=clocks(times[1])),
                physical_rollouts=0,certified=False)


def report(anchor,doc,actor,commitment,seal):
    cat,panel,example = load(anchor)
    reserve,cases = registration(panel,actor)
    need(pin(reserve)==commitment and set(doc)=={'registration','records'} and pin(doc)==seal and
         enc(doc['registration'])==enc(reserve) and type(doc['records']) is list and len(doc['records'])==128,
         'registration, completeness or seal mismatch')
    rows = []
    previous = {r['header']:r for r in example}
    for k,c,r in zip(reserve['keys'],cases,doc['records'],strict=True):
        need(set(r)=={'key','turn'} and r['key']==k and enc(r['turn'])!=enc(previous[c['header']]),
             'wrong order, key or archived receipt')
        rows.append(r['turn'])
    return dict(actor=actor,kind='external-interleaved',commitment=commitment,seal=seal,**summary(rows,cases,cat))


def demo(anchor):
    cat,panel,example = load(anchor)
    return dict(actor=panel['archived_actor'],kind='archived-two-batches',**summary(example,panel['cases'],cat))


def run(anchor,actor,commitment,directory,load_frames,exchange):
    """Use a fresh private path. Only exchange may reach the isolated, stateless participant.

    The caller enforces the hard timeout and access restrictions externally. A
    failure leaves its spent key on disk, never an automatic retry or a score.
    """
    cat,panel,_ = load(anchor)
    reserve,cases = registration(panel,actor)
    root = Path(directory).resolve()
    need(pin(reserve)==commitment and not root.is_relative_to(HERE),'unregistered or unsafe directory')
    root.mkdir()
    save(root/'registration.json',reserve)
    records,cache = [],{}
    for key,c in zip(reserve['keys'],cases,strict=True):
        need(not (root/'STOP').exists(),'operator stop')
        i = c['index']
        if i not in cache:
            cache[i] = tuple(load_frames(i))
        packet = wire.packet(cue(c),cache[i])
        need(sha(packet)==c['packet'],'not the two original RGB frames; do not issue')
        unit = root/key
        unit.mkdir()
        save(unit/'spent.json',dict(key=key,packet=c['packet']))
        start = perf_counter_ns()
        raw = exchange(packet,120)
        ns = perf_counter_ns()-start
        need(type(raw) is bytes and 0<ns<LIMIT and len(raw)<=256,'malformed or late tool call')
        with (unit/'reply.bin').open('xb') as out:
            out.write(raw)
        value = next((v for v in ('near','far') if raw in (enc({'first':v}),enc({'first':v})+b'\n')),None)
        need(value is not None,'not a canonical tool call')
        row = dict(key=key,turn=dict(header=c['header'],packet=c['packet'],value=value,wait_ns=ns))
        save(unit/'receipt.json',row)
        records.append(row)
    doc = dict(registration=reserve,records=records)
    seal = pin(doc)
    report(anchor,doc,actor,commitment,seal)
    save(root/'ledger.json',doc)
    return seal



def html(result):
    """A self-contained view of the *same* validated record set; no external assets."""
    from html import escape
    card = result['card']
    q,s = card['questions'],card['starts']
    a,b = q['accuracy'],q['behavior']
    n = q['n']
    def fraction(v,d=n):
        return f'{v}<small> / {d}</small>'
    def tile(label,val,caption):
        return f'<section>{label}<strong>{val}</strong><span>{caption}</span></section>'
    def positions(value):
        return {'first_both':'first twice','last_both':'last twice','near_both':'near twice','far_both':'far twice'}[value]
    def mark(value):
        label = dict(both='✓ / ✓',neither='× / ×',gained='× / ✓',lost='✓ / ×')[value]
        return f'<b class="{value}">{label}</b>'
    details = []
    for r in result['decisions']:
        details.append(f"<tr><td>{r['index']:02d} · {escape(r['room'])}</td><td>{'AB' if not r['requested'] else 'BA'}</td>"
                       f"<td>{r['target']}</td><td>{r['original']} → {r['reversed']}</td>"
                       f"<td>{positions(r['behavior'])}</td><td>{mark(r['accuracy'])}</td></tr>")
    lines = []
    for room,r in card['by']['room'].items():
        k = r['behavior']['first_both']
        lines.append(f'<tr><td>{escape(room)}</td><td>{r["original"]}/{r["n"]}</td>'
                     f'<td>{r["reversed"]}/{r["n"]}</td><td>{k}/{r["n"]}</td></tr>')
    shift = a['lost']+a['gained']
    example = result['kind']=='archived-two-batches'
    status = ('Archived Qwen3-VL-2B-Instruct · two batches, not randomized' if example else
              'External worker · interleaved · provenance not certified')
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tool order · matched visual decisions</title><style>
body{{font:16px/1.5 system-ui,sans-serif;color:#192d39;background:#f6f6f2;margin:0 auto;padding:32px 5%;max-width:1040px}}
h1{{font-size:clamp(30px,5vw,52px);line-height:1.13;letter-spacing:-.04em;margin:18px 0}}h2{{font-size:21px;margin:22px 0 10px}}
header{{color:#136958;font-weight:700;font-size:13px;letter-spacing:.08em}}p,span,footer,small{{color:#495f6a}}small{{font-size:16px}}
.grid,.cols{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin:24px 0}}.cols{{grid-template-columns:1fr 1fr}}
section,article,details{{background:white;padding:18px;border:1px solid #dce3e3;border-radius:12px}}strong{{display:block;font-size:36px;letter-spacing:-.03em}}span{{font-size:13px}}
table{{width:100%;border-collapse:collapse;font-size:14px;white-space:nowrap;text-align:left;font-variant-numeric:tabular-nums}}td,th{{padding:9px 6px;border-bottom:1px solid #dce3e3}}.lost,.gained,.both,.neither{{font-weight:650}}
.lost{{color:#a33920;background:#fff2e7}}.gained{{color:#165794;background:#ecf6fe}}.both{{color:#00614e;background:#eef8f1}}.neither{{color:#524b61;background:#f3f1fa}}
summary{{cursor:pointer;font-weight:bold}}details,article{{overflow:auto}}footer{{font-size:13px;overflow-wrap:anywhere;margin-top:28px}}article h2{{margin-top:0}}
@media(max-width:850px){{.grid{{grid-template-columns:1fr 1fr}}.cols{{grid-template-columns:1fr}}}}@media(max-width:480px){{.grid{{grid-template-columns:1fr}}}}
</style><header>VLA-DIAG &nbsp; / &nbsp; RUA &nbsp; / &nbsp; INTERFACE CHECK</header>
<h1>Same images. Same instruction.<br>Two tool orders.</h1>
<p>{status}. Two movable objects, one fixed reference. Only the two tool descriptions trade places.</p>
<div class="grid">{tile('Original correct',fraction(q['original']),'Tool selected, not executed')}
{tile('Swapped correct',fraction(q['reversed']),'Same 64 requests')}
{tile('Changed selection',fraction(shift),'Correctness flipped either way')}
{tile('Four answers correct',fraction(s['all_correct'],s['n']),'Both instructions × both menus')}</div>
<div class="cols"><article><h2>Which answers changed?</h2><table><tr><th>Original ↓</th><th>Swapped ✓</th><th>Swapped ×</th></tr>
<tr><th>Correct</th><td class="both">{a['both']} retained</td><td class="lost">{a['lost']} lost</td></tr>
<tr><th>Wrong</th><td class="gained">{a['gained']} gained</td><td class="neither">{a['neither']} both wrong</td></tr></table>
<p>Same position: {b['first_both']} first twice, {b['last_both']} last twice. Same tool: {b['near_both']} near twice, {b['far_both']} far twice.</p></article>
<article><h2>Which workspaces?</h2><table><tr><th>Surface</th><th>Original</th><th>Swapped</th><th>First twice</th></tr>{''.join(lines)}</table></article></div>
<details><summary>Inspect all {n} matched requests</summary><table><tr><th>Start</th><th>Order</th><th>Target</th><th>Choice</th><th>Pattern</th><th>Correct?</th></tr>{''.join(details)}</table></details>
<footer>32 starts · 64 instructions · 128 presentations · no physical rollouts. Counts are paired, not independent robot successes. This does not identify a training or architectural cause.<br>Actor: {escape(result['actor'])} · Card: {pin(result)}</footer></html>'''


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pin',required=True)
    cli.add_argument('--html',type=Path,help='Optional fresh path for a paired HTML card')
    cmd = cli.add_subparsers(dest='op',required=True)
    cmd.add_parser('example')
    cmd.add_parser('register').add_argument('actor')
    check = cmd.add_parser('score')
    check.add_argument('path',type=Path)
    for name in ('actor','commitment','seal'):
        check.add_argument('--'+name,required=True)
    opt = cli.parse_args()
    if opt.op=='example':
        result = demo(opt.pin)
    elif opt.op=='register':
        reg,_ = registration(load(opt.pin)[1],opt.actor)
        result = dict(commitment=pin(reg),actor=opt.actor,calls=len(reg['keys']))
    else:
        result = report(opt.pin,order.read(opt.path),opt.actor,opt.commitment,opt.seal)
    if opt.html:
        need(opt.op!='register','no answers to display')
        with opt.html.open('xb') as out:
            out.write(html(result).encode('utf8'))
    print(json.dumps(result,ensure_ascii=True,sort_keys=True,indent=2,allow_nan=False))
