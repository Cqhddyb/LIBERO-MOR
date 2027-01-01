"""Visual release timing: audit real one-turn decisions and their executed opposite without a simulator."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent
ROOT = S.parents[1]
MODEL = S/'codex-397-rua-menu-8b'
sys.path[:0] = [str(HERE), str(ROOT/'scripts'), str(MODEL)]
import vla_diag_rua_lift as host
import vla_diag_rua_load_window as window
import vla_diag_rua_contact_decision as prior
import peer397 as peer
from vla_diag_rua_lift import need, ref, task, canonical, digest, sha, valid, read, save, source

GATE = '8cea70d5874066fe4879831ac154d2d1bc21aad8de45e58e0e7abed48a55dca9'
ORDER = {'pilot': [0], 'rest': [7, 8, 15]}
MODES = ('live', 'inverse')
INDEX = [0, 7, 8, 15]
SIZE = 256*256*3


def texts(i):
    return tuple(task.generate(i, j)[0]['instruction'] for j in range(4))


def ask_high(i, j):
    return (j+INDEX.index(i)) % 2 == 0


def prompt(i, j):
    claim = ('The target is now raised well above its original height.' if ask_high(i, j) else
             'The target is now close to its original height.')
    return (f'User: {texts(i)[j]}.\nYou supervise a robot holding the requested object. Images in order: '
            'front at the original grasp before lifting, front now, wrist now. Compare the height of the '
            f'object NOW to the height in the first image.\nStatement: {claim}\nReturn one JSON object '
            'whose only key is "feedback" and whose boolean value is the truth value of that statement. '
            'No explanation or Markdown.')


def adapter(i, end, mode):
    pattern = "ROLE, END, TEXTS = 'template', 0, ()"
    text = (HERE/'agent443.py').read_text(encoding='utf8')
    need(mode in (*MODES, 'skill') and end in (150, 210) and text.count(pattern) == 1, 'bad template')
    return text.replace(pattern, f'ROLE, END, TEXTS = {mode!r}, {end}, {texts(i)!r}').encode('ascii')


def originals():
    units = {}
    for phase in ORDER:
        doc = ref.ref.read(ref.HERE/(phase+'.json.gz'))
        for group in doc['groups']:
            i = group['index']
            if i not in INDEX:
                continue
            units[i] = group['units'][:4]
            for j, unit in enumerate(units[i]):
                r = unit['motion']['signals']
                g = host.judge(r, j)
                need(g['strict'] and g['first_lowered'] <= 210 and host.load(r[149], j//2) and
                     abs(r[209][4*(j//2)+2]) <= 10000 and (r[209][13] >> (2*(j//2))) & 3 == 3 and
                     g['grips'][0]['start'] <= 100 <= 210 <= g['grips'][0]['end'], 'unqualified handoff')
    need(sorted(units) == INDEX, 'missing start')
    return units


def tapes(store, i, units):
    group = ref.group(i)
    out = []
    for j, u in enumerate(units):
        m = u['motion']
        key = group['keys'][j]
        folder = store/key
        data = (folder/'applied.bin').read_bytes()
        need(read(folder/'issued.spent') == m['key'] == key and read(folder/'verified.json') == u and
             read(folder/'measured.json') == {k:u[k] for k in ('motion','wall_ns')} and
             read(folder/'replay.spent') == dict(motion=digest(m), commands=m['commands']) and
             sha((folder/'input.bddl').read_bytes()) == group['bddl'][j] and sha(data) == m['commands'] and
             len(data) == 7840 and all(-1 <= x <= 1 for x in struct.unpack('<1960f', data)), 'private tape drift')
        out.append(data)
    return out


def override(tape, end, hold):
    need(type(hold) is bool and end in (150, 210) and len(tape) == 7840, 'wrong intervention')
    data = bytearray(tape)
    for t in range(end, end+40):
        k = t*28
        if t < end+10:
            data[k:k+24] = bytes(24)
        data[k+24:k+28] = struct.pack('<f', 1. if hold else -1.)
    return bytes(data)


def proof(tape):
    # Digest the sequence of executed block and per-channel hashes, not just the proposal.
    rows = []
    for k in range(0, len(tape), 280):
        b = tape[k:k+280]
        rows.append([sha(b), *[sha(b''.join(b[t+a:t+c] for t in range(0,280,28))) for a,c in ((0,24),(24,28))]])
    return dict(commands=sha(tape), blocks=digest(rows))


def batches(phase):
    for i in ORDER[phase]:
        for end in ((210,150) if INDEX.index(i)%2 else (150,210)):
            yield f'{i:02d}-{end}', i, end


def history():
    earlier = read(MODEL/'turns.json')+sum(read(S/'codex-399-rua-matched-visual-return'/'plan.json')['phases'].values(), [])
    for d in ('codex-407-rua-retry-supervisor', 'codex-411-rua-code-position-factorial', 'codex-415-rua-live-sensor-controls'):
        earlier.extend(read(S/d/'plan.json')['registration'])
    for phase in read(S/'codex-413-rua-live-takeover'/'plan.json')['batches'].values():
        for arm in phase.values():
            earlier.extend(arm['calls'])
    return {k:{r[k] for r in earlier if k in r} for k in ('key','packet','header')}


def register(seen, data):
    for k in seen:
        need(valid(data[k]) and data[k] not in seen[k], 'invalid or repeated '+k)
    for k in seen:
        seen[k].add(data[k])


def design(store=None):
    cat = host.catalog()
    units = originals()
    need(peer.gate() == GATE, 'wrong frozen 8B worker')
    old = history()
    source_keys = {k for g in ref.locked()['groups'] for k in g['keys']}
    old_tapes = {u['motion']['commands'] for phase in ORDER for g in ref.ref.read(ref.HERE/(phase+'.json.gz'))['groups'] for u in g['units']}
    for d in ('codex-439-rua-loaded-handback','codex-441-rua-grip-fallback'):
        for mode, p in read(S/d/'release.json')['plans'].items():
            source_keys.update(j['key'] for j in p['jobs'])
            old_tapes.update(u['trace']['commands'] for u in ref.ref.read(S/d/(mode+'.json.gz'))['units'])
    src = [Path(__file__), HERE/'agent443.py', HERE/'bridge443.py', Path(window.__file__), Path(prior.__file__)]
    spec = dict(gate=GATE, medium=peer.SNAPSHOT, protocol=peer.lock(), history=digest({k:sorted(v) for k,v in old.items()}),
                sources={f.name:source(f) for f in src}, order=ORDER, batches={})
    previous = read(HERE/'plan.json') if store is None else None
    for phase in ORDER:
        for label, i, end in batches(phase):
            if store:
                parts = tapes(store, i, units[i])
                motor = dict(asset=sha(b''.join(parts)), inputs=list(map(sha, parts)),
                             outputs=[[proof(override(p, end, hold)) for hold in (False,True)] for p in parts])
            else:
                motor = previous['batches'][label]['motor']
            need(motor['inputs'] == [u['motion']['commands'] for u in units[i]] and valid(motor['asset']) and
                 len(motor['outputs']) == 4 and all(len(x)==2 for x in motor['outputs']), 'wrong inputs')
            for x in motor['outputs']:
                for b in x:
                    need(b['commands'] not in old_tapes and valid(b['commands']) and valid(b['blocks']), 'reused branch')
                    old_tapes.add(b['commands'])
            plans = {m:host.freeze(cat,[f'438-{i:02d}'],sha(adapter(i,end,m)),sha(adapter(i,end,'skill')),motor['asset'],10)
                     for m in MODES}
            for plan in plans.values():
                for j in plan['jobs']:
                    need(j['key'] not in source_keys, 'reused control')
                    source_keys.add(j['key'])
            queries = [dict(ask_high=ask_high(i,j), prompt=sha(prompt(i,j).encode())) for j in range(4)]
            spec['batches'][label] = dict(motor=motor,plans=plans,queries=queries)
    if previous:
        need(canonical(spec) == canonical(previous), 'specification drift')
    return cat, spec, units


def permit(spec, phase, issuer):
    need(valid(issuer), 'bad issuer')
    return dict(spec=digest(spec), phase=phase, issuer=issuer, batches=[b for b,_,_ in batches(phase)],
                model_calls=8*len(ORDER[phase]), executions=16*len(ORDER[phase]))



def query_key(turn):
    return dict(packet=turn['packet'], header=turn['header'], key=digest([prior.VERSION, GATE, turn['packet']]))


def outcome(u, end, hold, proof, j):
    t, blocks, signals = u['trace'], u['blocks'], u['record']['signals']
    q = end//10
    need([b['writer'] for b in t['blocks']] == ['skill']*q+['direct']*(28-q) and
         t['commands'] == proof['commands'] and proof['blocks'] == digest([[b[k] for k in ('applied','axes','grip')]
                                                                         for b in blocks]), 'unplanned action')
    need(blocks[q]['axes'] == sha(bytes(240)) and
         all(b['grip'] == sha(struct.pack('<f', 1. if hold else -1.)*10) for b in blocks[q:q+4]), 'wrong grip')
    grade = host.judge(signals, j)
    ev = window.events(signals, j, t['blocks'], 10)
    need(len(ev) == int(end == 150) and not any(e['censored'] for e in ev), 'bad exposure')
    return dict(hold=hold, events=ev, **{k:grade[k] for k in ('strict','tolerant','nominal20','regrasp','first_hold',
                'first_lowered','first_high_loss','final20','lost_after_done')})


def paired(units, reference, end):
    x, y = units
    q = end//10
    packets = [[b['packet'] for b in u['trace']['blocks'][:q+1]] for u in units]
    need(packets[0] == packets[1] and x['blocks'][:q] == y['blocks'][:q] and
         x['record']['signals'][:end] == y['record']['signals'][:end] == reference[:end], 'unmatched prefix')
    for k, (a,b) in enumerate(zip(x['blocks'],y['blocks'],strict=True)):
        need(a['axes'] == b['axes'] and (a['grip'] != b['grip']) == (q <= k < q+4), 'not a grip contrast')
    return [packets[0][10], packets[0][-1]]


def audit_batch(data, label, i, end, doc, seen):
    cat, spec, originals_ = data
    batch = spec['batches'][label]
    need(set(doc) == {*MODES, 'calls'} and len(doc['calls']) == 4, 'partial batch')
    fixture = read(MODEL/'gate.json')
    for m in MODES:
        p = batch['plans'][m]
        host.verify(cat, p, digest(p), doc[m], digest(doc[m]))
    rows = []
    for j, call in enumerate(doc['calls']):
        need(set(call) == {'turn','images','observations'} and len(call['images']) == 3, 'unexpected model input')
        turn = call['turn']
        value = peer.src.check_turn(turn, prompt(i,j), call['images'], 'feedback', fixture)
        register(seen, query_key(turn))
        units = [doc[m]['units'][j] for m in MODES]
        packet_ids = paired(units, originals_[i][j]['motion']['signals'], end)
        trace = units[0]['trace']
        elapsed = trace['blocks'][end//10]['upper_ns']
        need(type(value) is bool and call['observations'] == packet_ids and turn['wait_ns'] < elapsed,
             'not tied to the actual decision')
        hold = value == ask_high(i,j)
        choices = [outcome(u, end, h, batch['motor']['outputs'][j][int(h)], j)
                   for u,h in zip(units, (hold,not hold), strict=True)]
        rows.append(dict(start=i, role=j, end=end, ask_high=ask_high(i,j), answer=value, hold=hold,
                         correct=hold == (end==150), images=call['images'], before=packet_ids[0],
                         live=choices[0], inverse=choices[1], model_ns=turn['ns'], roundtrip_ns=turn['wait_ns'],
                         callback_ns=elapsed, wall_ns=units[0]['record']['wall_ns'],
                         policy_wait_ns=units[0]['record']['wait_ns'], camera=trace['camera']))
    return rows


def distribution(ns):
    items = sorted(ns)
    n = len(items)
    need(n and all(type(x) is int and x > 0 for x in items), 'bad timing')
    return dict(count=n, total=sum(items), lower_median=items[(n-1)//2], p95=items[(n*95+99)//100-1])


def counts(rows):
    live = [r['live']['strict'] for r in rows]
    foil = [r['inverse']['strict'] for r in rows]
    def branch(mode):
        return dict(**{k:sum(r[mode][k] for r in rows) for k in ('strict','tolerant','nominal20','regrasp','lost_after_done')},
                    nominal_only=sum(r[mode]['nominal20'] and not r[mode]['strict'] for r in rows),
                    window=window.summary([e for r in rows for e in r[mode]['events']]))
    return dict(n=len(rows), true_answers=sum(r['answer'] for r in rows), hold=sum(r['hold'] for r in rows),
                correct=sum(r['correct'] for r in rows), live=branch('live'), inverse=branch('inverse'),
                selected_only=sum(a and not b for a,b in zip(live,foil,strict=True)),
                missed=sum(b and not a for a,b in zip(live,foil,strict=True)),
                both=sum(a and b for a,b in zip(live,foil,strict=True)), neither=sum(not (a or b) for a,b in zip(live,foil,strict=True)),
                always_hold_strict=sum(r['live' if r['hold'] else 'inverse']['strict'] for r in rows),
                always_open_strict=sum(r['inverse' if r['hold'] else 'live']['strict'] for r in rows))


def summarize(indices, rows):
    cells = {(r['start'], r['role'], r['end']):r for r in rows}
    need(len(cells) == len(rows) == len(indices)*8, 'duplicate or missing cell')
    patterns = Counter()
    for i in indices:
        for j in range(4):
            a,b = [cells[i,j,t] for t in (150,210)]
            need(a['before'] == b['before'] and a['images'][0] == b['images'][0] and
                 a['images'][1:] != b['images'][1:] and a['ask_high'] == b['ask_high'], 'unpaired visual inputs')
            patterns[''.join('H' if r['hold'] else 'O' for r in (a,b))] += 1
    return dict(starts=len(indices), requests=len(rows)//2, decisions=len(rows), executions=2*len(rows),
                simulated_ns_per_execution=14_000_000_000, high_then_low={k:patterns[k] for k in ('HO','HH','OO','OH')},
                total=counts(rows), high=counts([r for r in rows if r['end']==150]), near=counts([r for r in rows if r['end']==210]),
                by_statement={k:counts([r for r in rows if r['ask_high'] == (k=='high')]) for k in ('high','near')},
                by_start={str(i):counts([r for r in rows if r['start']==i]) for i in indices},
                timing_ns={k:distribution(r[k] for r in rows) for k in ('model_ns','roundtrip_ns','callback_ns','policy_wait_ns','wall_ns')},
                live_camera={k:sum(r['camera'][k] for r in rows) for k in ('requests','captures','hits')}, rows=rows)


def used(phase):
    seen = history()
    if phase == 'rest':
        old = ref.ref.read(HERE/'pilot.json.gz')
        need(digest(old) == read(HERE/'pilot.seal.json')['evidence'], 'pilot drift')
        for batch in old.values():
            for c in batch['calls']:
                register(seen, query_key(c['turn']))
    return seen


def assess(data, phase, doc):
    seen = used(phase)
    need(set(doc) == {b for b,_,_ in batches(phase)}, 'incomplete blocks')
    rows = [r for label,i,end in batches(phase) for r in audit_batch(data,label,i,end,doc[label],seen)]
    return summarize(ORDER[phase], rows)


def check(data, phase):
    permit_row = read(HERE/(phase+'.release.json'))
    need(permit_row == permit(data[1], phase, permit_row['issuer']), 'permission drift')
    raw = gzip.decompress((HERE/(phase+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(raw == (canonical(doc)+'\n').encode('ascii'), 'noncanonical data')
    result = assess(data, phase, doc)
    need(read(HERE/(phase+'.seal.json')) == dict(evidence=digest(doc), report=digest(result)), 'changed release')
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument('--freeze', type=Path, metavar='PERMANENT_LEDGER')
    action.add_argument('--release', choices=ORDER)
    action.add_argument('--verify', choices=(*ORDER,'both'))
    cli.add_argument('--issuer')
    cli.add_argument('--expect')
    cli.add_argument('--out', type=Path)
    a = cli.parse_args()
    if a.freeze:
        trial = design(a.freeze)
        save(HERE/'plan.json', trial[1])
    data = design()
    print('plan', digest(data[1]))
    if a.release:
        if a.release == 'rest':
            check(data, 'pilot')
        release = permit(data[1], a.release, a.issuer)
        save(HERE/(a.release+'.release.json'), release)
        print('proposed', digest(release))
    if a.verify:
        if a.verify == 'both':
            report = summarize(INDEX, [r for phase in ORDER for r in check(data, phase)['rows']])
        else:
            report = check(data, a.verify)
        if a.expect:
            need(digest(report) == a.expect, 'unexpected report')
        if a.out:
            save(a.out, report)
        print(digest(report), canonical({k:v for k,v in report.items() if k not in ('rows','by_statement','by_start')}))
