"""Rebuild 05d/09b cards, same-object motion paths and paired changes without a simulator.

Counts are derived from public event rows. Ledger, replay and trajectory commitments are
private-audit bindings, not enough to replay physics or authenticate policy execution.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

import changes_panel as panel
import external_projection as base
from vla_diag_compare import compare_panels, compare_runs, verified
from vla_diag_motion import motion_report
from vla_diag_stages import need

HERE = Path(__file__).resolve().parent
sha = base.v.canonical_json_sha256
SCHEMA = 'vla-diag-public-motion-v1'
ATTEMPT = ('grasp','lift','transport','break_step','clear3','goal_at_clear3','forced_overlap','censored_by_shift')
FIELDS = dict(order='applicable manifest, then requested target order', target=['touch','attempts'],
              attempt=list(ATTEMPT))


def expected(arm):
    need(arm=='repeat' or arm in panel.ARMS, 'Unknown policy')
    return None if arm=='repeat' else panel.identity(arm)


def compact(record):
    out = []
    for t in record['targets']:
        attempts = []
        for a in t['attempts']:
            need(set(a)==set(ATTEMPT),'Unexpected motion payload')
            attempts.append([a[k] for k in ATTEMPT])
        out.append([t['touch'],attempts])
    return out


def restore(data):
    # Only the target event sequence is projected. Do not synthesize a trace hash or a replay receipt.
    return {'targets':[dict(touch=t,attempts=[dict(zip(ATTEMPT,a,strict=True)) for a in attempts])
                       for t,attempts in data]}


def unpack(doc,arm):
    need(doc['schema']==SCHEMA and doc['arm']==arm and doc['fields']==FIELDS,'Unexpected motion schema')
    card,stages,rows = base.unpack(doc['base'],expected(arm))
    data = doc['events']
    need(len(data)==len(rows) and re.fullmatch('[a-f0-9]{64}',doc['private_trace_commitment']) and
         sha([doc['private_trace_commitment'],card['card_sha256'],data])==doc['events_sha256'],
         'Motion events changed')
    for row,packed in zip(rows,doc['base']['rows'],strict=True):
        row['motion'] = restore(data[packed[0]])
    motion = motion_report(rows,card)
    need(motion['status']=='observed' and sha(motion)==doc['motion_sha256'],'Motion report changed')
    return dict(card=card,stages=stages,motion=motion),rows


def project(root,arm):
    card,rows = verified(root)
    core = base.pack(card,rows,expected(arm))
    motion = motion_report(rows,card)
    need(motion['status']=='observed','Motion was not recorded')
    ordered = sorted(zip(core['rows'],rows,strict=True),key=lambda p:p[0][0])
    events = [compact(r['motion']) for _,r in ordered]
    trace = sha([[p[0],r['motion']['trace_sha256']] for p,r in ordered])
    doc = dict(schema=SCHEMA,arm=arm,fields=FIELDS,base=core,events=events,private_trace_commitment=trace,
               events_sha256=sha([trace,card['card_sha256'],events]),motion_sha256=sha(motion))
    reports,_ = unpack(doc,arm)
    need(reports['motion']==motion,'Lossy motion projection')
    return doc


def require_core(card):
    need(card['provenance']['split']=='core' and not card['provenance']['nc'], 'Expected all of Core')


def repeat_report(prior,repeat,*,core=True):
    before,stages,old = base.unpack(prior)
    reports,new = unpack(repeat,'repeat')
    other = repeat['base']
    if core:
        require_core(before)
        require_core(reports['card'])
    for field in ('non_timing_ledger_sha256','handover_by_index'):
        need(prior[field]==other[field], 'Changed underlying trajectories')
    need(sorted(prior['rows'])==sorted(other['rows']), 'Changed baseline events')
    without_id = lambda doc:{k:v for k,v in doc.items() if k!='card_sha256'}
    need(without_id(stages)==without_id(reports['stages']), 'Changed stage counts')
    diff = compare_panels((before,old),(reports['card'],new))
    need(diff['common']==len(old)==len(new), 'Unmatched repetition')
    return dict(repeat=reports,changes=diff)


def changes_report(doc):
    need(doc['schema']=='vla-diag-public-changes-v1' and set(doc['policies'])==set(panel.ARMS),
         'Three prespecified conditions required')
    reports,panels,changes = {},{},{}
    for arm in panel.ARMS:
        r,rows = unpack(doc['policies'][arm],arm)
        require_core(r['card'])
        reports[arm] = r
        panels[arm] = r['card'],rows
    for left,right in panel.PAIRS:
        key = left+'-to-'+right
        diff = compare_panels(panels[left],panels[right])
        need(diff['common']==560,'Incomplete overlap')
        changes[key] = diff
    need(doc['comparisons_sha256']=={k:sha(d) for k,d in changes.items()},'Paired changes differ')
    return dict(**reports,changes=changes)


def project_changes(root):
    for split in ('smoke','core'):
        checked = panel.audit_panel(root/split,split)
        need(checked==json.loads((root/(split+'-receipts.json')).read_bytes()),'Panel receipt mismatch')
    policies = {a:project(root/'core'/a,a) for a in panel.ARMS}
    private = {}
    for left,right in panel.PAIRS:
        key = left+'-to-'+right
        report = compare_runs(root/'core'/left,root/'core'/right)
        need(report==json.loads((root/(key+'.json')).read_bytes()),'Private comparison differs')
        private[key] = report
    doc = dict(schema='vla-diag-public-changes-v1',policies=policies,
               comparisons_sha256={k:sha(d) for k,d in private.items()})
    need(changes_report(doc)['changes']==private,'Lossy pair projection')
    return doc


def summary(reports):
    for arm,r in reports.items():
        if arm=='changes':
            continue
        c = r['card']
        clean = r['stages']['by_probe']['s0']
        print(arm,c['card_sha256'])
        print('clean strict / 100:',clean['strict']['k'], 'tasks at least 1..5:',
              c['diagnostics']['tasks_at_least_1_to_5'], 'strict20 then lost:',
              clean['strict20_then_terminal_loss'])
        print('swapped first-grasp x strict:',c['diagnostics']['binding']['all']['first_grasp'])
    pairs = reports['changes']
    if 'repeat' in reports:
        pairs = {'repeat vs prior':pairs}
    for pair,diff in pairs.items():
        print(pair,'common:',diff['common'],'strict gains / losses by probe:')
        for probe,r in diff['by_probe'].items():
            if r['common']:
                s = r['strict']
                print(' ',probe,s['after_only'],s['before_only'],'of',s['n'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['repeat','changes'])
    parser.add_argument('--prior',type=Path,default=HERE/'external_core.json')
    parser.add_argument('--projection',type=Path)
    parser.add_argument('--private',type=Path,help='Export only after verification; never overwrite')
    parser.add_argument('--report',choices=['card','motion','stages','changes','all','markdown',
                                           'sensors','sensors-markdown','attempts','attempts-markdown',
                                           'attempt-changes','attempt-changes-markdown',
                                           'binding','binding-markdown'])
    parser.add_argument('--pair',choices=[a+'-to-'+b for a,b in panel.PAIRS],
                        help='Required for changes with markdown, binding or paired motion reports')
    args = parser.parse_args()
    paired_motion = args.report in ('attempt-changes','attempt-changes-markdown')
    if paired_motion and args.mode!='changes':
        parser.error('Paired motion needs two instrumented runs; 03 was not instrumented')
    if bool(args.pair)!=(args.mode=='changes' and (paired_motion or args.report in
                                                 ('markdown','binding','binding-markdown'))):
        parser.error('Pass --pair only for changes with markdown, binding or paired motion reports')
    paired = args.mode=='changes'
    path = args.projection or HERE/('policy_changes.json' if paired else 'motion_core.json')
    if paired:
        rebuild = changes_report
    else:
        prior = json.loads(args.prior.read_bytes())
        rebuild = lambda doc: repeat_report(prior,doc)
    if args.private:
        data = project_changes(args.private) if paired else project(args.private,'repeat')
        rebuild(data)
        raw = json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False)
        with path.open('x',encoding='utf8',newline='\n') as f:
            f.write(raw+'\n')
    document = json.loads(path.read_bytes())
    reports = rebuild(document)
    if paired_motion or args.report in ('binding','binding-markdown'):
        if paired:
            left,right = args.pair.split('-to-')
            old = reports[left]['card'],unpack(document['policies'][left],left)[1]
            new = reports[right]['card'],unpack(document['policies'][right],right)[1]
        else:
            old,_,rows = base.unpack(prior)
            old = old,rows
            new = reports['repeat']['card'],unpack(document,'repeat')[1]
        if paired_motion:
            from vla_diag_attempt_changes import report, render
            data = report(old,new)
        else:
            from vla_diag_binding import binding_report, render
            data = binding_report(*new,before=old)
        if args.report.endswith('-markdown'):
            print(render(data),end='')
        else:
            print(json.dumps(data,sort_keys=True,indent=2,allow_nan=False))
    elif args.report in ('sensors','sensors-markdown','attempts','attempts-markdown'):
        if args.report.startswith('attempts'):
            from vla_diag_attempts import attempt_report as build, render as show
        else:
            from vla_diag_sensors import sensor_report as build, render as show
        policies = document['policies'] if paired else {'repeat':document}
        views = {arm:build(reports[arm]['card'],unpack(policies[arm],arm)[1]) for arm in sorted(policies)}
        if args.report.endswith('-markdown'):
            for arm,summary in views.items():
                print('# '+arm+'\n\n'+show(summary))
        else:
            print(json.dumps(views,sort_keys=True,indent=2,allow_nan=False))
    elif args.report=='markdown':
        from vla_diag_report import render
        if paired:
            left,right = args.pair.split('-to-')
            text = render(**reports[right],before=reports[left]['card'],diff=reports['changes'][args.pair])
        else:
            text = render(**reports['repeat'],before=base.rebuild(prior)[0],diff=reports['changes'])
        print(text,end='')
    elif args.report:
        if args.report=='changes':
            reports = reports['changes']
        elif args.report!='all':
            reports = {a:r[args.report] for a,r in reports.items() if a!='changes'}
        print(json.dumps(reports,sort_keys=True,indent=2,allow_nan=False))
    else:
        summary(reports)
        print('Rebuilt event reports only; no new physics replay, ranking or mechanism claim.')
