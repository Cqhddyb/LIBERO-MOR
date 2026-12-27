"""Recount full Hybrid trials and compare only identical pre-recovery conditions."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

import exam116 as exam
from exam116 import HERE, PLAN, control, encode, live, need, parent, sha, sim, write
from vla_diag_rua_completion import completion, fraction
from vla_diag_rua_recovery import Recovery, compare

FROZEN = 'df4eeba5c6ca5a9cc7965a408f1b727dfec37413089d825ce2e2c04c4ca18223'
PILOT = 'c9e1e3233d23d98f9cd49ff9d20ec7785b851b7fb38fb3509d39c6a60834c5d7'


def strict(row):
    return row['physical']['process']['terminal']['strict']


def recovery(r):
    ds = r['online']['decisions']
    key = sha(encode([r[k] for k in ('init','goal','switch','fault')]))
    prefix = sha(encode([r['physical']['prefixes'],[d['reply']['query'] for d in ds[:3]]]))
    terminal = sha(encode([r['replay'],ds[3]['reply']['query']]))
    _,_,action,claim = live.words(r)
    return Recovery(key,prefix,action,terminal,strict(r),claim)


def panel(items):
    rows = [i['row'] for i in items]
    profile = parent.group(rows)
    direct = [r['row'] for r in items if r['control']['direct'] is not None]
    profile.update(actual_direct=fraction(len(direct),len(rows)),direct_ticks=20*len(direct),
                   strict_given_direct=fraction(sum(strict(r) for r in direct), len(direct)),
                   invalid_recovery=sum(live.words(r)[2]=='INVALID' for r in rows),
                   reporting=completion((strict(r),live.words(r)[3]) for r in rows),
                   declarations_at_wrong_pick=completion((strict(r),live.words(r)[3]) for r in rows
                                                       if not live.count([r])['correct_pick']),
                   recovery_input_tokens=sum(i['queries'][2]['input_tokens'] for i in items),
                   recovery_output_tokens=sum(i['queries'][2]['reply']['tokens'] for i in items),
                   cost=parent.clocks(items))
    return profile


def summary(doc):
    need(set(doc)=={'protocol','frozen','gates','records'} and doc['protocol']==sim.PROTOCOL
         and doc['frozen']==exam.checked()==FROZEN, 'wrong roster')
    records = doc['records']
    need(len(records)==len(PLAN)==32 and sha(encode(records[:4]))==PILOT,'wrong total or pilot')
    need(set(doc['gates'])=={r['gate'] for r in records}, 'missing gate')
    for key,gate in doc['gates'].items():
        exam.verify_gate(gate)
        need(sha(encode(gate))==key,'changed inference gate')
    identifiers = set()
    by_mode = {mode:[] for mode in control.FORMATS}
    for i,item in enumerate(records):
        r = exam.validate(i,item)
        by_mode[PLAN[i].interface].append(item)
        identifiers.update((r['key'],m['call_id']) for m in item['trace']['model_usage']['by_source']['gateway'])
    need(len(identifiers)==128 and len({r['trace']['manifest_sha256'] for r in records})==1, 'call or worker drift')
    for i in range(0,32,4):
        exam.paired(records[i:i+4])
    effects = {}
    for name,sl in [('all',slice(None)),('normal',slice(0,None,2)),('interrupted',slice(1,None,2))]:
        effects[name] = compare(*[[recovery(r['row']) for r in v[sl]] for v in by_mode.values()])
    lengths = Counter(str(b['queries'][2]['input_tokens']-a['queries'][2]['input_tokens'])
                      for a,b in zip(*by_mode.values(),strict=True))
    panels = {k:panel(v) for k,v in by_mode.items()}
    costs = parent.clocks(records)
    need(costs['control_steps']==8960 and costs['model_calls']==128,'partial execution')
    # Count the final return at tick 280, but not as an opportunity for another action.
    grants = [e for item in records for e in item['control']['grants']]
    return dict(protocol=sim.PROTOCOL,roster=FROZEN,ledger=sha(encode(doc)+b'\n'),
                episodes=32,conditions=16,normal_interrupted_pairs=8,scene_graphs=1,layouts=2,
                cost=costs,grants=len(grants),returned=sum(e['returned'] for e in grants),
                actionable_returns=sum(e['can_act'] for e in grants),
                profiles=panels,alias_to_literal=effects,recovery_input_token_delta=dict(lengths),
                free_trajectory=False,official_aspire=False,pace=False,practice=0)


def export(source):
    need(not list(source.glob('*.pending')) and len(list(source.glob('*.json')))==32,'unsettled attempt')
    doc = dict(protocol=sim.PROTOCOL,frozen=FROZEN,
               records=[json.loads((source/f'{i:02d}.json').read_bytes()) for i in range(32)],
               gates={p.stem:json.loads(p.read_bytes()) for p in source.glob('*.gate')})
    payload = encode(doc)+b'\n'
    need(not any(k in payload for k in (b'/data/',b'/home/',b'\\',b'http:',b'https:',b'base64')), 'private information')
    report = summary(doc)
    need(not (HERE/'card.json').exists(),'already exported')
    with (HERE/'episodes.json.gz').open('xb') as f:
        f.write(gzip.compress(payload,mtime=0))
    write(HERE/'card.json',report)


def checked_data():
    raw = gzip.decompress((HERE/'episodes.json.gz').read_bytes())
    doc = json.loads(raw)
    report = summary(doc)
    need(report['ledger']==sha(raw) and encode(report)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),
         'receipt or card drift')
    return report,doc['records']


def display(report):
    def fmt(r):
        return f"{r['n']}/{r['d']}" if r['d'] else 'NA'
    print('116 | 32 complete trials, 16 conditions, one permitted direct override | returns',
          f"{report['returned']}/{report['grants']}")
    for mode,p in report['profiles'].items():
        g = p['correctly_routed_release_pairs']
        print(mode,'| actual direct',fmt(p['actual_direct']),'| strict normal',fmt(p['normal']['strict']),
              '| interrupted',fmt(p['fault']['strict']),'| both appropriate',fmt(g['appropriate_both']),
              '| false DONE / DONE',fmt(p['reporting']['false_done_among_done']))
    e = report['alias_to_literal']['all']
    print('alias -> literal | action changed / valid pairs',fmt(e['action_changed']),
          '| invalid pairs',e['invalid_action_pairs'],'| strict gain/loss',e['strict']['gain'],e['strict']['loss'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    if args.export:
        export(args.export)
    display(checked_data()[0])
