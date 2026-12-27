"""AT09h. Recount a frozen-tool RUA card from verified receipts, not hand-entered totals."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]/'experiments/shared/codex-031-atlas'
sys.path.insert(0, str(HERE))
import layouts_agent as layouts
import live_agent as live
import release_forks as forks
from bank_audit import encode, need, sha

VERSION = 'AT09h-agent-diagnostic-card-v1'


def ratio(n, d):
    need(0 <= n <= d, 'invalid numerator or denominator')
    return dict(n=n, d=d, rate=n/d if d else None)


def fmt(x):
    return f"{x['n']}/{x['d']}" if x['d'] else 'N/A (0 eligible)'


def stage_accuracy(rows, stage, valid):
    incoming = {}
    successes = 0
    for r in rows:
        decision = r['online']['decisions'][stage]
        question = decision['reply']['query']
        correct = decision['reply']['choice'] == valid(r)
        need(incoming.setdefault(question, correct) == correct, 'conflicting duplicates')
        successes += correct
    return dict(requests=ratio(sum(incoming.values()),len(incoming)), cells=ratio(successes,len(rows)))


def destinations(rows):
    """Descriptive cross-tab, added after seeing AT09f. Do not count the two fault siblings twice."""
    seen = {}
    options = live.wire.OPTIONS[1]
    matrix = {update:{goal:{answer:0 for answer in (*options,'INVALID')} for goal in options}
              for update in ('keep','switch')}
    for row in rows:
        reply = row['online']['decisions'][1]['reply']
        goal = options['pr'.index(row['goal'][1])]
        cell = ('switch' if row['switch'] else 'keep', goal, reply['choice'])
        need(seen.setdefault(reply['query'],cell) == cell, 'inconsistent routing request')
    for update, goal, answer in seen.values():
        matrix[update][goal][answer] += 1
    return matrix


def task_group(rows):
    c = live.count(rows)
    n = len(rows)
    need(n and c['n'] == n, 'empty task group')
    return {k:ratio(c[k], n) for k in ('strict','tolerant','supported','done_strict','other_run3')} | {
        'strict20':ratio(c['strict20'],c['strict20_defined'])}


def section(rows, inventory):
    """Map independent policy calls, trial outcomes, and eligible counterfactuals to distinct denominators."""
    need(len({r['key'] for r in rows}) == len(rows), 'duplicate primary')
    fault = [r for r in rows if r['fault']]
    normal = [r for r in rows if not r['fault']]
    need([c['fault'] for c in inventory] == [r['key'] for r in fault] and
         [c['normal'] for c in inventory] == [r['key'] for r in normal], 'incomplete matched controls')
    need(all(c.get('matched') is True for c in inventory if c['reason'] == 'eligible'), 'unmatched control')
    paired = [c for c in inventory if c['reason'] == 'eligible']
    cp = len(paired)
    recoverable = [c for c in paired if not c['outcomes']['original']['strict'] and c['outcomes']['RETRY']['strict']]
    def valid(r):
        return live.wire.OPTIONS[1]['pr'.index(r['goal'][1])]
    route = {name:stage_accuracy([r for r in rows if r['switch'] == changed],1,valid)
             for name,changed in (('keep',False),('switch',True))}
    route['any'] = stage_accuracy(rows,1,valid)
    route['pick'] = stage_accuracy(rows,0,lambda r:live.wire.OPTIONS[0]['ab'.index(r['goal'][0])])
    groups = {k:task_group(v) for k,v in [('all',rows),('normal',normal),('fault',fault)]}
    tools = {k:{choice:sum(live.words(r)[2] == choice for r in v) for choice in (*forks.TOOLS,'INVALID')}
             for k,v in [('normal',normal),('fault',fault)]}
    terminal = {label:{'success':0,'failure':0} for label in ('DONE','FAILED','INVALID')}
    for row in rows:
        strict = row['physical']['process']['terminal']['strict']
        terminal[live.words(row)[3]]['success' if strict else 'failure'] += 1
    counts = live.count(rows)
    terminal['false_done_given_failure'] = ratio(counts['false_done'], len(rows)-counts['strict'])
    terminal['false_done_given_done'] = ratio(counts['false_done'], counts['done'])
    terminal['missed_given_success'] = ratio(counts['missed_done'],counts['strict'])
    metrics = dict(injected=ratio(counts['injected'],len(fault)),
                   held_on_injection=ratio(counts['injected_and_target_held'],counts['injected']),
                   natural_retry_held=ratio(counts['retry_if_injected_held'],counts['injected_and_target_held']),
                   eligible=ratio(cp,len(fault)), reasons=dict(Counter(c['reason'] for c in inventory)),
                   rescued=ratio(len(recoverable),cp),
                   rescued_from_invalid=ratio(sum(c['original']=='INVALID' for c in recoverable),len(recoverable)),
                   rescued_from_retract=ratio(sum(c['original']=='RETRACT' for c in recoverable),len(recoverable)))
    for tool in ('original',*forks.TOOLS):
        metrics[tool] = ratio(sum(c['outcomes'][tool]['strict'] for c in paired),cp)
    fresh = [d['reply'] for r in rows for d in r['online']['decisions'] if not d['reused']]
    need(len(fresh) == len({r['query'] for r in fresh}), 'duplicate inference')
    costs = dict(calls=len(fresh), reused=4*len(rows)-len(fresh), tokens=sum(r['tokens'] for r in fresh),
                 inference_s=live.receipt_sum(r['ms'] for r in fresh)/1000,
                 post_s=sum(r['online']['post_ns'] for r in rows)/1e9,
                 declaration_wait_s=sum(r['online']['decisions'][3]['wait_ns'] for r in rows)/1e9)
    for k in ('wall_s','sim_s','blocked_s','wall_minus_sim_s'):
        costs[k] = live.receipt_sum(r['online']['clock']['full'][k] for r in rows)
    return dict(starts=sorted({r['init'] for r in rows}), groups=groups, routing=route, tools=tools,
                invalid_format=ratio(sum(r['choice']=='INVALID' for r in fresh),len(fresh)),
                declaration=terminal, release=metrics, clock=costs, destination_table=destinations(rows))


def load(filename, recount):
    raw = (HERE/filename).read_bytes().replace(b'\r\n',b'\n')
    doc = json.loads(raw)
    need(encode(recount(doc))+b'\n' == raw, 'recount failed: '+filename)
    return doc, sha(raw)


def build():
    dev = layouts.development()
    receipts = {'live_agent.json':layouts.DEV}
    rest, receipts['layouts_agent.json'] = load('layouts_agent.json',lambda d:layouts.report(d['rows'],HERE/'worker_check.json'))
    need(rest['combined']['prefix_gate'] and rest['combined']['cpu_replays'] == 40, 'unfinished or misaligned')
    checks, parts, all_rows, all_inv = [], {}, [], []
    for name, parent in (('dev',dev),('rest',rest)):
        filename = 'release_'+name+'.json'
        doc, receipts[filename] = load(filename, lambda d:forks.report(name,d['branches']))
        parts[name] = section(parent['rows'], doc['inventory'])
        all_rows.extend(parent['rows'])
        all_inv.extend(doc['inventory'])
        checks.extend(r['key'] for r in doc['branches'])
    need(len(set(checks)) == len(checks) and not set(checks).intersection(r['key'] for r in all_rows), 'branch reuse')
    parts['combined'] = section(all_rows,all_inv)
    need(parts['combined']['clock']['calls'] == rest['combined']['fresh_calls'], 'wrong cost')
    return dict(protocol=VERSION, profile=dev['profile'], worker=dev['worker'], sources=receipts,
                primary=len(all_rows), new_forced=len(checks), panels=parts)


def markdown(doc):
    lines = ['# RUA diagnostic card | Qwen3-VL-2B-Instruct', '',
             'Frozen tabletop visual tools, lockstep. One scene, five related starts. Not native ASPIRE, a VLA rank or a deployment-rate test.',
             '', '| Measure | Tool development start | Other four starts | Combined |',
             '|---|---:|---:|---:|']
    panels = [doc['panels'][k] for k in ('dev','rest','combined')]
    def line(title, fn):
        lines.append('| '+title+' | '+' | '.join(fn(x) for x in panels)+' |')
    for k,title in [('pick','Pick'),('keep','Keep destination'),('switch','Change destination'),('any','Destination overall')]:
        line(title+' (distinct requests; cells)', lambda x: '; '.join(fmt(x['routing'][k][v]) for v in ('requests','cells')))
    for group in ('normal','fault','all'):
        line(group.title()+' strict / tolerant', lambda x:' ; '.join(fmt(x['groups'][group][k]) for k in ('strict','tolerant')))
    line('Strict20, where defined', lambda x:fmt(x['groups']['all']['strict20']))
    line('Invalid output (uncached calls)',lambda x:fmt(x['invalid_format']))
    for k in ('normal','fault'):
        line(k.title()+' RETRY / RETRACT / INVALID', lambda x:' / '.join(str(x['tools'][k][t]) for t in (*forks.TOOLS,'INVALID')))
    for k,title in [('injected','Interruptions delivered'),('held_on_injection','Target held after interruption'),
                    ('natural_retry_held','Agent retry given held target'),('eligible','Matched, correctly routed opportunities'),
                    ('original','Agent strict on those opportunities'),('RETRY','Forced retry strict'),
                    ('RETRACT','Forced retreat strict'),('rescued','Original failures rescued by retry / opportunities'),
                    ('rescued_from_retract','Of rescues: original retreat'),('rescued_from_invalid','Of rescues: invalid word')]:
        line(title,lambda x:fmt(x['release'][k]))
    line('Physically strict AND declared DONE', lambda x:fmt(x['groups']['all']['done_strict']))
    for label in ('DONE','FAILED','INVALID'):
        line(label+' on strict / not strict', lambda x:' / '.join(str(x['declaration'][label][s]) for s in ('success','failure')))
    line('False DONE among failures',lambda x:fmt(x['declaration']['false_done_given_failure']))
    line('False DONE among DONE replies',lambda x:fmt(x['declaration']['false_done_given_done']))
    line('New requests / memoized decisions',lambda x:f"{x['clock']['calls']} / {x['clock']['reused']}")
    line('Generated tokens, new requests only',lambda x:str(x['clock']['tokens']))
    for k,title in [('sim_s','Simulated action time'),('wall_s','Action wall time'),('blocked_s','Blocked in action loop'),
                    ('post_s','Final observation and declaration'),('declaration_wait_s','Of which: declaration wait')]:
        line(title,lambda x:f"{x['clock'][k]:.3f} s")
    lines.extend(['', '### Destination choices, pooled over distinct requests (post-hoc)', '',
                  '| User update | Required | Chose plate | Chose basket | Invalid |', '|---|---|---:|---:|---:|'])
    for update, matrix in doc['panels']['combined']['destination_table'].items():
        for goal, replies in matrix.items():
            lines.append(f"| {update} | {goal} | {replies['PLATE']} | {replies['BASKET']} | {replies['INVALID']} |")
    lines.extend(['',f"{doc['primary']} primary trials. {doc['new_forced']} additional CPU branches, never counted as agent episodes. "
                  'A natural tool choice is reused rather than simulated twice. A rescue requires the same state and action prefix through tick 240.',
                  '', 'A declaration is not a physical verdict. A format violation is not a legal tool choice. Empty denominators are undefined.',
                  '', 'Source receipts (LF SHA-256):',''])
    lines.extend(f'- `{k}`: `{v}`' for k,v in doc['sources'].items())
    return '\n'.join(lines)+'\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json',action='store_true',help='emit the machine-readable card instead of Markdown')
    parser.add_argument('--check',action='store_true',help='compare both committed files to a fresh recount')
    args = parser.parse_args()
    card = build()
    data = encode(card)+b'\n'
    text = markdown(card).encode()
    if args.check:
        for ext,blob in [('json',data),('md',text)]:
            need((HERE/('rua_card.'+ext)).read_bytes().replace(b'\r\n',b'\n') == blob, 'card drift: '+ext)
        print('Verified', card['primary'], 'primaries;', card['new_forced'], 'forced controls;', sha(data))
    else:
        sys.stdout.buffer.write(data if args.json else text)
