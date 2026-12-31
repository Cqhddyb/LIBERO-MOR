"""One offline process report for a sealed 322 pilot or the complete 332 example.

Not a host. Never executes a submitted program. Inputs are the organizer's
receipts and independently retained plan and ledger digests, never a score file.
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path
from string import Template
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_rua_retry_trace as trace
from vla_diag_rua_retry_trace import need, pin, panel

HERE = trace.SHARED/'codex-366-rua-process-report'
PILOT = panel.b.pilot
EXAMPLES = {
    'pilot-2b': (panel.large.small, '4dde074112bfaf81de16243ad5ea1eb9822643d14c65ff147bf4faf93dba308c',
                 'e4ea4ed9efd614eec7e942d63bb4b3989e9e928e3986da1b4deaff98eec79d77'),
    'pilot-8b': (panel.large, '1b2d1b4ab0aaacadc62e738cb1427cf942c22bc1390d601935a10f2f9c08a19a',
                 '3ab69ba37bfde0ed1aaacbd860dd42b1e00757f9c794c8981a2e425306c7bf0a'),
}
TITLE = {'pilot-2b':'Qwen3-VL-2B-Instruct', 'pilot-8b':'Qwen3-VL-8B-Instruct',
         'transfer-8b':'Qwen3-VL-8B-Instruct', 'external':'External supervisor'}


def middle(q, row, event, paths):
    """Evidence available before the B decision. A second refusal still used a full middle block."""
    doc = row['receipt']
    if len(doc['returns']) == 1:
        need(event.get('stop_at') == 280, 'unissued middle block')
        return None, None, None, None
    retry = doc['decisions'][0]['value'] == 'true'
    # fresh.control checks the actual prefix. Both B continuations must have identical first 560 ticks.
    branch = paths[2 if retry else 0]
    physical = branch['physical']
    name = panel.b.h.judge.names(branch['ticket']['scene'])[0]
    fingers = physical['streams']['fingers']
    mask = fingers[name][280:560]
    held = (all(c in '13' for c in physical['streams']['atoms'][q['goal'].split('-')[0]][550:560])
            and all(s[550:560]=='0'*10 for s in fingers.values()))
    stage = trace.event_reader.classify(physical['events'][1], mask) if retry else 'not_requested'
    data = ('retry' if retry else 'wait', stage, any(c!='0' for c in mask), held)
    end = event['end']
    if end is not None:
        need(data==(event['action'],end['stage'],end['contact'],end['held_560']), 'inconsistent middle block')
    else:
        need(event['stop_at']==560, 'unverified second refusal')
    return data


def position(q, ticket, row, event, paths):
    """A flat, non-identifying row. No private packets, messages, hashes of images or action arrays."""
    doc, end = row['receipt'], event['end']
    ticks = len(doc['returns'])*280
    need(q['index']==row['index']==event['index'] and row['replay']['ticks']==ticks==event.get('stop_at',840),
         'misaligned position')
    action, stage, contact, held = middle(q,row,event,paths)
    verdicts = ('strict','low_impact','witnessed')
    outcome = {k:end[k] if end is not None else None for k in verdicts}
    b_correct = wait = result = recovered = retained = None
    if end is not None:
        need(all(doc['outcome'][k] is outcome[k] for k in verdicts), 'changed endpoint')
        b_correct = (doc['decisions'][1]['value']=='true') == (q['goal']=='ap-br')
        if action=='retry':
            wait = end['wait_strict']
            result = ('neither','gain','loss','both')[int(end['strict'])+2*int(wait)]
            recovered = (event['start']=='wrong_bin' and stage=='carry' and end['witnessed'] and not wait)
            retained = (event['start']=='ready' and stage!='carry' and end['strict'] and wait and
                        held and end['held_840'] and end['uninterrupted'])
    camera = sum(d['camera_ns'] for d in doc['decisions'])
    blocked = sum(d['wait_ns'] for d in doc['decisions'])
    return dict(position=row['index'], surface=ticket['scene'].split('--')[1], start=event['start'],
                ticks=ticks, stop_at=event.get('stop_at'), middle=action, stage=stage, contact_a=contact,
                held_560=held, b_route_correct=b_correct, **outcome, wait_strict=wait, matched=result,
                recovered_with_carry=recovered, retained_uninterrupted=retained,
                control_ns=doc['wall_ns'], camera_ns=camera, blocked_ns=blocked, sim_ns=doc['simulated_us']*1000)


def clock_totals(clocks, adapter, service, positions):
    def total(field):
        return sum(x[field] for x in positions)
    control = clocks['inside_elapsed']['control']['total']
    inside = {name:cost['total'] for name,cost in clocks['inside_control'].items()}
    exchange = adapter['peer_exchange_within_wait_ns']
    need(control==sum(inside.values())==total('control_ns') and
         clocks['simulated']['total']==total('sim_ns')==total('ticks')*50_000_000 and
         clocks['wall_minus_sim']['total']==control-total('sim_ns') and
         inside['camera']==total('camera_ns') and
         inside['blocked']==total('blocked_ns')==adapter['host_wait_ns']>=exchange>=0 and
         (service is None or 0<=service<=exchange) and clocks['model_compute'] is None,
         'control, simulation or nested waiting drift')
    return dict(control=control, simulated=total('sim_ns'), control_minus_simulated=control-total('sim_ns'),
                inside_control=inside, exchange_inside_blocked=exchange, service_inside_exchange=service,
                isolated_model_compute=None)


def assemble(source, evidence, host, rows, inputs, bank, switches, losses, service, verified=None):
    """Private projection after the original admission gates; never accept a client score."""
    n = 640 if source=='transfer-8b' else 16
    need([r['index'] for r in rows]==list(range(n)) and len(inputs)==n and len(bank)==2*n,
         'incomplete or reordered panel')
    grants = panel.live.handbacks(rows)
    clocks = panel.live.clocks(rows, PILOT.fresh.PROFILE)
    need(host['grants']==grants and grants['positions']==n and
         (verified is not None)==(n==640),'different panel or hand-backs')
    if verified is not None:
        need(len(verified)==n and pin(clocks)==pin(host['clocks']),'changed transfer evidence')
    else:
        timing = host['timing']
        need(clocks['inside_elapsed']['control']==timing['control_wall'] and clocks['simulated']==timing['sim'] and
             clocks['inside_control']['camera']==timing['camera_ns'] and clocks['inside_control']['blocked']==timing['wait_ns'],
             'pilot clock mismatch')
    events, positions = [], []
    for i, ((q,ticket,_),row) in enumerate(zip(inputs,rows,strict=True)):
        base = 4*(i//2)
        paths = bank[base:base+4]
        event = verified[i] if verified is not None else trace.review(q,row,paths)
        positions.append(position(q,ticket,row,event,paths))
        events.append(event)
    summary = trace.summarize(events)
    scores = panel.live.diagnosis(host['score'])
    counts, paired = summary['complete']['counts'], summary['retry']['matched']
    need(scores['resets']*4==n and len({tuple(q['objects']) for q,_,_ in inputs})==(44 if n==640 else 1) and
         {p['surface'] for p in positions}==set(trace.exchange.SURFACES), 'coverage mismatch')
    for metric,outcome in scores['outcomes'].items():
        need(outcome['overall']==panel.live.fraction(counts[metric],n) and
             sum(p[metric] is True for p in positions)==counts[metric], 'different outcome')
        if metric in paired:
            for side in ('gain','loss'):
                need(outcome['retry_'+side+'_at_chosen_destination']==paired[metric].get(side,0), 'different control')
    issued = [p for p in positions if p['middle']=='retry']
    need(len(issued)==scores['decisions']['retry']['yes'] and
         len(issued)==summary['retry']['n']+sum(p['stop_at']==560 for p in issued) and
         Counter(p['matched'] for p in issued if p['matched'])==paired['strict'] and
         all(sum(p[key] is True for p in issued)==summary[key]
             for key in ('recovered_with_carry','retained_uninterrupted')) and
         summary['complete']['n']==grants['complete_paths'] and
         counts['strict_only']==scores['strict_without_witness'] and
         counts['strict']==losses['finished'] and sum(losses.values())==n and
         sum(p['b_route_correct'] is True for p in positions)==scores['decisions']['second_destination']['yes'],
         'retry, stop or first loss accounting')
    card = dict(schema='rua-four-table-process-v1',source=source,evidence=evidence,positions=n,
                object_pairs=len({tuple(q['objects']) for q,_,_ in inputs}),position_digest=pin(positions),
                control_grants=grants,diagnosis=scores,first_loss_strict=losses,required_switch_strict=switches,
                requests=host['adapter']['peer_calls'],clock_ns=clock_totals(clocks,host['adapter'],service,positions),
                retries_issued=len(issued),issued_stages=dict(Counter(p['stage'] for p in issued)),
                retries_without_endpoint=len(issued)-summary['retry']['n'],paired_retries=summary['retry']['n'],
                matched_strict=paired['strict'],retained_uninterrupted=summary['retained_uninterrupted'],
                recovered_with_carry=summary['recovered_with_carry'],event_digest=pin(events),new_trials=0,new_calls=0)
    return card, positions


def pilot_report(ledger, report, joined=None, source='external'):
    host = report['host']
    evidence = dict(proof=report['proof'], participant=report['participant'], ledger=host['seal'], plan=host['plan'],
                    host_report=pin(report), worker=report['worker_seal'])
    service = host['adapter'].get('model_service_within_exchange_ns')
    if joined is not None:
        evidence.update(proof='matched_cpu_calls',joined=pin(joined),worker=joined['worker'])
        service = joined['calls']['service_within_exchange_ns']
    bank = PILOT.panel.read(PILOT.panel.CONTROL/'pilot.json.gz')
    need(pin(bank)==PILOT.panel.SEALED and pin(ledger)==host['seal'],'different pilot archive')
    sw = host['switches']['fixed_goal']['strict']
    return assemble(source,evidence,host,ledger['records'],PILOT.inputs(),bank,
                    panel.live.fraction(sw['both_correct_and_completed'],sw['physical']['must_switch']),
                    report['decisions']['outcomes']['strict']['partition'],service)


def external(ledger, plan, seal, worker=None, worker_seal=None):
    report = panel.large.public.participant(ledger,plan,seal,worker,worker_seal)
    return pilot_report(ledger,report)


def example(name):
    if name in EXAMPLES:
        reader, seal, anchor = EXAMPLES[name]
        folder = reader.HERE/'pilot'
        ledger, worker, receipt = panel.large.read(folder)
        joined = reader.report(ledger,worker,receipt,seal,anchor)
        panel.large.public.verify(joined,folder/'card.json')
        return pilot_report(ledger,joined['participant'],joined,name)
    need(name=='transfer-8b','unregistered transfer')
    verified, events = trace.build()
    root = trace.exchange.PANEL
    idx, host = trace.read(root/'index-8b.json'), trace.read(root/'report-8b.json')
    need(pin(idx)==trace.INDEX and pin(host)==trace.REPORT and
         pin(verified)==pin(trace.read(trace.HERE/'card.json'))==trace.CARD and verified['trace']==pin(events),
         'different transfer evidence')
    rows = []
    for block, lock in enumerate(idx['receipts']):
        ledger, _, receipt = panel.large.read(root/'receipts'/f'8b-{block:02d}')
        need(pin(receipt)==lock and pin(ledger)==receipt['ledger'],'changed transfer block')
        rows.extend(ledger['records'])
    sw = host['required']['fixed_goal']['strict']
    evidence = dict(proof='matched_cpu_calls',index=trace.INDEX,host_report=trace.REPORT,events=trace.CARD)
    return assemble(name,evidence,host,rows,panel.b.inputs(),panel.receive.reference(),
                    panel.live.fraction(sw['correct_strict'],sw['n']),host['first_lost']['strict'],
                    host['service_within_exchange_ns'],events)


def render(card):
    """A single self-contained, printable page. The template is repository code, not participant input."""
    d, g, clock = card['diagnosis'], card['control_grants'], card['clock_ns']
    ends, choices = d['outcomes'], d['decisions']
    costs = clock['inside_control']
    losses = card['first_loss_strict']
    def ratio(x):
        return f"{x['yes']}/{x['n']}" if x['n'] else 'N/A'
    def seconds(ns):
        return f'{ns/1e9:,.3f}' if ns is not None else 'N/A'
    def width(part, whole):
        return f'{100*part/whole:.4f}' if whole else '0'
    def pct(x):
        return f"{100*x['rate']:.2f}%" if x['rate'] is not None else 'N/A'
    strict = ends['strict']
    confirmation = {'declared':'Declared identity · host only', 'matched_calls':'Matched worker calls',
                    'matched_cpu_calls':'Matched CPU worker calls'}
    fields = dict(name=TITLE[card['source']], proof=confirmation[card['evidence']['proof']],
                  cohort='Transfer' if card['source']=='transfer-8b' else 'Pilot', positions=card['positions'],
                  resets=d['resets'], pairs=card['object_pairs'], digest=pin(card),
                  strict=ratio(strict['overall']), percent=pct(strict['overall']),
                  low=ratio(ends['low_impact']['overall']), witnessed=ratio(ends['witnessed']['overall']),
                  switch=ratio(card['required_switch_strict']), four=ratio(strict['all_four']),
                  no_path=losses['no_path'], first=losses['first_closed']+losses['first_invalid'],
                  second=losses['second_closed']+losses['second_invalid'], misses=card['positions']-losses['finished'],
                  handback=f"{g['returned_on_tick']}/{g['issued']}", unissued=g['unissued_after_invalid'],
                  first_stop=g['first_invalid'], second_stop=g['second_invalid'], complete=g['complete_paths'],
                  retry=card['retries_issued'], cut=card['retries_without_endpoint'], paired=card['paired_retries'],
                  ready=ratio(choices['retry_when_ready']), wrong=ratio(choices['retry_when_wrong']),
                  held=card['retained_uninterrupted'], recovered=card['recovered_with_carry'],
                  requests=card['requests'], sim=seconds(clock['simulated']), wall=seconds(clock['control']),
                  camera=seconds(costs['camera']), blocked=seconds(costs['blocked']),
                  service=seconds(clock['service_inside_exchange']), delta=seconds(clock['control_minus_simulated']),
                  other=seconds(clock['control']-costs['camera']-costs['blocked']),
                  camera_pct=width(costs['camera'],clock['control']), blocked_pct=width(costs['blocked'],clock['control']))
    for stage in trace.event_reader.STAGES:
        fields[stage] = card['issued_stages'].get(stage,0)
    for outcome in ('gain','both','loss','neither'):
        fields[outcome] = card['matched_strict'].get(outcome,0)
    template = Template((HERE/'template.html').read_text(encoding='utf-8'))
    return template.substitute({k:escape(str(value)) for k,value in fields.items()})


def files(card, positions):
    need(pin(positions)==card['position_digest'] and len(positions)==card['positions'], 'different position table')
    buffer = io.StringIO(newline='')
    table = csv.DictWriter(buffer,fieldnames=list(positions[0]),lineterminator='\n')
    table.writeheader()
    for row in positions:
        table.writerow({k:int(v) if type(v) is bool else v for k,v in row.items()})
    return {'card.json':json.dumps(card,sort_keys=True,indent=2,allow_nan=False)+'\n',
            'positions.csv':buffer.getvalue(), 'report.html':render(card)}


def export(report, folder, verify=False):
    outputs = files(*report)
    if not verify:
        folder.mkdir(mode=0o700)
    for name, text in outputs.items():
        if not verify:
            with (folder/name).open('xb') as stream:
                stream.write(text.encode('utf-8'))
        need((folder/name).read_bytes().replace(b'\r\n',b'\n')==text.encode('utf-8'), 'different '+name)
    return {k:sha256(v.encode('utf-8')).hexdigest() for k,v in outputs.items()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--example',choices=(*EXAMPLES,'transfer-8b'))
    mode.add_argument('--ledger',type=Path,help='complete canonical pilot ledger, JSON or .gz')
    cli.add_argument('--plan',help='independently registered pilot plan SHA-256')
    cli.add_argument('--seal',help='independently retained host-ledger SHA-256')
    cli.add_argument('--worker',type=Path,help='only when required by the pilot plan')
    cli.add_argument('--worker-seal')
    output = cli.add_mutually_exclusive_group()
    output.add_argument('--out',type=Path,help='new directory for HTML, JSON and CSV')
    output.add_argument('--verify',type=Path,help='rebuild in memory and compare to a previous export')
    a = cli.parse_args()
    if a.out and a.out.exists():
        cli.error('--out requires a new directory')
    if a.example:
        if any(arg is not None for arg in (a.plan,a.seal,a.worker,a.worker_seal)):
            cli.error('cannot attach pilot data to an example')
        result = example(a.example)
    else:
        if not a.plan or not a.seal or (a.worker is None)!=(a.worker_seal is None):
            cli.error('provide both --plan and --seal; use --worker and --worker-seal together')
        worker = PILOT.archive(a.worker) if a.worker else None
        if a.worker and type(worker) is not dict:
            cli.error('invalid worker ledger')
        result = external(PILOT.archive(a.ledger),a.plan,a.seal,worker,a.worker_seal)
    if a.out or a.verify:
        digests = export(result,a.out or a.verify,verify=a.verify is not None)
        print(json.dumps(dict(canonical=pin(result[0]),sha256_lf=digests),sort_keys=True))
    else:
        print(json.dumps(result[0],sort_keys=True,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
