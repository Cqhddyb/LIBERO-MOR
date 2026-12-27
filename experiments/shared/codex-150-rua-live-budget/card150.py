"""Paired measurements, conditional on a fixed routing prefix. No autonomous task score."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

import exam150 as exam
from live150 import HERE, VERSION, bank, encode, need, r, sha, skill
from vla_diag_rua_timed import timed_report

PILOT = 'bb32a1d274432c1458707eb9a1aeb02f691eb288202eee4030d28a4023bb3d13'
PHYSICS = 'd334c6afcce58a8bba1dffe2fa85fdb6ff2e4c59c47aba15ef665167635aaed6'


def detail(item):
    s,p = (item['physics'][key] for key in ('spec','primary'))
    jobs,leaves = bank.reference()
    i = p['reference']
    leaf = leaves[i]['physical']
    bank.runner.verify(jobs[i],leaf)
    # Only assign an outcome after matching *all* actions and states to the independent judge.
    target = leaf['outcomes'][s['route']]
    held = None
    if p['ticks']>=240:
        held = target['target_mask']==3
        need(held==s['fault'] and len(leaf['common']['held'])==int(held),'not an eligible release pair')
    strict = None
    if p['ticks']==280:
        need(p['prefix']==r.reference(i),'wrong terminal history')
        strict = target['process']['terminal']['strict']
    f = p['final']
    calls = p['calls']
    cost = dict(key=s['key'],ticks=p['ticks'],wall_ns=p['wall_ns'],strict=strict,final=f,
                camera_ns=p['wait_ns'],call_ns=sum(c['wait_ns'] for c in calls))
    return dict(slot=s['slot'],layout=s['layout'],mode=s['camera'],fault=s['fault'],end=p['end'],cost=cost,
                held=held,first_request=bool(calls),decision=p['decision'],terminal_request=len(calls)==2,
                delivered=bool(f and f['delivered']==2),accepted=p['end']=='terminal_received',
                raw=[c['reply']['choice'] for c in calls],claims=f['choice'] if f else None,
                motion_done=p['ticks']==280,report_started=f is not None,
                **{k:p[k] for k in ('direct','requests','captures','hits','received','grants','returns')})


def group(rows):
    report = timed_report([x['cost'] for x in rows],horizon=280,hz=20,limit_ns=r.LIMIT)
    counts = {k:sum(x[k] for x in rows) for k in ('direct','requests','captures','hits','received','grants',
              'returns','first_request','terminal_request','motion_done','delivered','report_started')}
    return dict(clock=report,counts=counts,exit_counts=dict(Counter(x['end'] for x in rows)),
                scenarios={name:dict(n=len(items),strict=sum(x['cost']['strict'] is True for x in items),
                        unknown=sum(x['cost']['strict'] is None for x in items),
                        choices=dict(Counter(x['decision'] or 'not_admitted' for x in items)),
                        accepted=sum(x['accepted'] for x in items),done=sum(x['claims']=='DONE' for x in items))
                        for name,items in (('normal',[x for x in rows if not x['fault']]),
                                           ('blocked',[x for x in rows if x['fault']]))})


def paired(pairs):
    def transitions(f):
        return dict(Counter('both' if f(a) and f(b) else 'repeat_only' if f(a) else 'cache_only' if f(b)
                            else 'neither' for a,b in pairs))
    opportunity = {key:transitions(lambda x:x[key]) for key in ('first_request','decision','motion_done',
                   'report_started','delivered','terminal_request','accepted')}
    shared = [(a,b) for a,b in pairs if a['decision'] and b['decision']]
    both = [(a,b) for a,b in shared if a['motion_done'] and b['motion_done']]
    identical = [(a,b) for a,b in both if a['decision']==b['decision']]
    # Same action sequence, two identical public inputs, both calls dispatched. Late calls retained.
    common = [(a,b) for a,b in identical if a['terminal_request'] and b['terminal_request']]
    def compare(key):
        times = [(a['cost'][key],b['cost'][key]) for a,b in common]
        return dict(lower=sum(y<x for x,y in times),higher=sum(y>x for x,y in times),
                    median_delta_ms=median((y-x)/1e6 for x,y in times) if times else None,
                    median_reduction_percent=median(100*(x-y)/x for x,y in times) if times else None)
    return dict(pairs=len(pairs),opportunity=opportunity,both_decided=len(shared),
                decision_differences=sum(a['decision']!=b['decision'] for a,b in shared),
                both_completed=len(both),strict_flips=sum(a['cost']['strict']!=b['cost']['strict'] for a,b in both),
                same_full_motion=len(identical),same_workload=len(common),
                raw_answer_differences=sum(a['raw']!=b['raw'] for a,b in common),
                matched_timing={k:compare(k) for k in ('wall_ns','camera_ns','call_ns')})


def summarize(doc,start):
    pin = exam.verify(doc,start)
    rows = [detail(item) for item in doc['rows']]
    grouped = [{x['mode']:x for x in rows[i:i+2]} for i in range(0,len(rows),2)]
    pairs = [(g['repeat'],g['cache']) for g in grouped]
    def by_mode(mode):
        items = [g[mode] for g in grouped]
        available = [(a,b) for a,b in zip(items[::2],items[1::2],strict=True) if a['held'] is False
                     and b['held'] is True and a['decision'] and b['decision']]
        correct = sum(a['decision']=='RETRACT' and b['decision']=='RETRY' for a,b in available)
        return dict(**group(items),release_pairs_with_two_decisions=len(available),selective=correct)
    return dict(ledger=sha(encode(doc)),physics=pin,rows=rows,paired=paired(pairs),
                by_first={m:paired([(a,b) for (a,b),x in zip(pairs,rows[::2],strict=True) if x['mode']==m])
                          for m in r.MODES},**{m:by_mode(m) for m in r.MODES})


def check_packets(docs,archive=None):
    # Recreate every complete question from independent camera bytes when available.
    if archive is not None:
        import numpy as np
        import vla_diag_rua_tree as tree
        pixels = tree.read_images(tree.Tree(),archive)
    hashes = []
    for doc in docs:
        for item in doc['rows']:
            i = item['physics']['spec']['slot']
            choices = []
            for q in item['queries']:
                h = q['reply']['query']
                if archive is not None:
                    meta,view = exam.context(i,choices)
                    rgb = np.frombuffer(pixels[tree.pixel_id(view['rgb'])],np.uint8).reshape(2,256,256,3)
                    raw = exam.live.wire.pack(meta,rgb)
                    k,text = exam.authorize(i,choices,raw)
                    exam.prior.verify_call(q,k,sha(raw),text,exam.MODE)
                hashes.append(h)
                choices.append(q['reply']['choice'])
    return dict(calls=len(hashes),distinct_packets=len(set(hashes)),ordered_packet_digest=sha(encode(hashes)))


def aggregate(pilot,transfer,archive=None):
    return dict(version=VERSION,grid=exam.GRID,development=summarize(pilot,0),transfer=summarize(transfer,4),
                questions=check_packets([pilot,transfer],archive))


def fresh(root,phase):
    slots = range(4) if phase=='pilot' else range(4,20)
    need(not list(root.glob('*.pending')),'unresolved dispatch')
    value = dict(gate=skill.read(root/(phase+'.gate')),rows=[skill.read(root/f'{i}.json') for i in slots])
    need(exam.verify(value,slots.start)==skill.read(root/(phase+'.complete')),'unclean session exit')
    return value


def check(archive=None):
    pilot = skill.read(HERE/'pilot.json')
    need(sha(encode(pilot))==PILOT and exam.verify(pilot,0)==PHYSICS,'pilot drift')
    raw = gzip.decompress((HERE/'transfer.json.gz').read_bytes())
    doc = json.loads(raw)
    need(raw==encode(doc)+b'\n','invalid transfer encoding')
    card = aggregate(pilot,doc,archive)
    need(encode(card)+b'\n'==skill.raw(HERE/'card.json'),'report drift')
    return card


def display(card):
    for split in ('development','transfer'):
        for mode in r.MODES:
            s = card[split][mode]
            c = s['clock']
            print('150 |',split,mode,'| timely declarations',c['accepted']['n'],'/',c['scheduled'],
                  '| strict',c['strict_among_complete']['n'],'/',c['strict_among_complete']['d'],
                  '| unknown',c['physical_unknown'],'| strict + timely DONE',c['verified_and_reported'],
                  '| supplied route, live deadline')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fresh',type=Path,help='directory of your own two complete coordinator sessions')
    parser.add_argument('--archive',type=Path,help='reconstruct every issued question from a 139 camera ZIP')
    args = parser.parse_args()
    root = args.fresh
    report = check(args.archive) if root is None else aggregate(fresh(root,'pilot'),fresh(root,'transfer'),args.archive)
    display(report)
    print(sha(encode(report)))
