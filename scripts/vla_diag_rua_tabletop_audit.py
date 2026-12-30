"""Offline four-table audit. Physical controls, a host self-test and a participant are distinct roles."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_tabletop_participant as t
from vla_diag_rua_tabletop_participant import pin, need, wire
import vla_diag_rua_decision_limits as limits
import vla_diag_rua_return_smoke as smoke

HERE = t.SHARED/'codex-328-rua-tabletop-audit'
VERSION = 'rua-tabletop-audit-v1'
METRICS = limits.METRICS


def participant(doc,lock,seal,worker=None,worker_seal=None):
    """Audit a declared enrollment, not the provenance of an arbitrary executable."""
    need(type(doc) is dict and pin(doc)==seal,'wrong participant archive')
    plan = doc['plan']
    need(plan['schema']==t.VERSION and plan['panel']=='four-table-pilot','not a four-table pilot')
    t.check_plan(plan,lock)
    cfg = plan['config']
    for fixture in (smoke.plan()['config'],t.panel.config()):
        need(all(cfg[k]!=fixture[k] for k in ('participant','peer')),'self-test identity or executable')
    dedicated = cfg['participant']==t.EIGHT
    need((worker is not None)==(worker_seal is not None)==dedicated and
         (not dedicated or pin(worker)==worker_seal),'missing, changed or extraneous worker evidence')
    host = t.score(doc,lock,seal,worker)
    loss = limits.external(doc,lock,seal,worker)
    need(loss['host_report']==pin(host) and loss['bank']==plan['reference']==t.panel.SEALED and
         loss['positions']==host['positions']==16 and host['participant_archive']==worker_seal,
         'inconsistent host and decision reports')
    return dict(schema=VERSION,role='participant',panel=plan['panel'],participant=cfg['participant'],
                program=cfg['peer'],worker_seal=worker_seal,proof='matched_calls' if dedicated else 'declared',
                host=host,decisions=loss)


def describe_participant(report):
    h = report['host']
    g,a,b = h['grants'],h['adapter'],h['first']
    n = h['positions']
    yield f"Four-table pilot | {h['resets']} resets, {n} positions | {report['proof']}"
    yield (f"Returned on tick {g['returned_on_tick']}/{g['issued']}; not issued {g['unissued_after_invalid']}; "
           f"stops at first/second return {g['first_invalid']}/{g['second_invalid']}")
    yield (f"Location {b['location_correct']}/{b['location_scorable']}; intent {b['intent_correct']}/{n}; "
           f"both right {b['both_readouts_correct']}; two wrong but first choice right {b['both_wrong_action_correct']}")
    for m,d in report['decisions']['outcomes'].items():
        p = d['partition']
        switches = h['switches']['fixed_goal'][m]
        yield (f"{m}: finished {p['finished']}/{n}; no path {p['no_path']}; "
               f"lost at first/second {p['first_closed']+p['first_invalid']}/{p['second_closed']+p['second_invalid']}; "
               f"same instruction, switch required: both finished {switches['both_completed']}/"
               f"{switches['physical']['must_switch']} (both correct and finished {switches['both_correct_and_completed']})")
    clock = h['timing']
    yield (f"{h['ticks']} ticks; ns: control wall {clock['control_wall']['total']}, sim {clock['sim']['total']}, "
           f"wall minus sim {clock['control_minus_sim']['total']}, camera incl. close {clock['camera_including_close_ns']['total']}")
    yield (f"Nested ns (do not add): host wait {a['host_wait_ns']} >= peer exchange "
           f"{a['peer_exchange_within_wait_ns']}; worker service {a.get('model_service_within_exchange_ns','unknown')}. "
           f"Outer/inner/repeated inner {a['outer_questions']}/{a['peer_calls']}/{h['repeated_inner']}")


FRAMES = '24b306bc41d9e7281cf594134a3aca94ec67a6152704ad3d2b5e4f13f10b6cee'
PILOT = '95d3fad4f19df8305d4925e8b741514931f160793ceb5830d7b5516c9495fad0'
EXCHANGE = '8a21e126b52064abc795e977eb1a31a784845c6b1162c2d2cc3b45032db969ed'
STOP_LEDGER = 'c169692219ac9b62626695128661c25f096c9cf3732f06fc6a5d9cd6be503070'
STOP_CARD = '2b9203019f6b0cd04c08401d95d19a4e63f4f3211374b0089cfcfbf3ab915a01'
read = t.panel.read


def checked(report,path,digest):
    need(pin(report)==digest==pin(read(path)),f'recount or published card drift: {path.parent.name}')
    return report


def physical(card):
    evidence = card['evidence']
    counts = {k:evidence[k] for k in ('starts','prefixes','intent_references','physical','control_ticks',
                                      'replay_ticks','ledger')}
    return dict(**counts,report=pin(card),opportunities=card['opportunities'])


def motion(mode,pilot):
    out = {}
    for m,row in mode['outcomes'].items():
        selected = row['correct_then_wait_wrong_then_retry']
        switches = row['fixed_goal']['required']
        reference = pilot['opportunities']['pairs']['fixed_goal'][m]
        need(switches['passed']['00']==reference['must_switch'] and switches['n']==reference['pairs'] and
             selected['n']==mode['positions']==pilot['intent_references'],'unmatched unmodified pilot')
        out[m] = dict(completed=selected['passed'],required=switches['passed'],pairs=switches['n'])
    return dict(order=mode['order'],positions=mode['positions'],outcomes=out)


def controls():
    sys.path[:0] = [str(t.SHARED/k) for k in ('codex-324-rua-text-baseline','codex-325-rua-block-fidelity',
                                              'codex-327-rua-intent-exchange')]
    import score324 as text
    import verify325 as channel
    import score327 as exchange
    frames = t.reference.frames
    views = [read(frames.HERE/(phase+'.json.gz')) for phase in ('pilot','rest')]
    camera = checked(frames.evaluate(*views),frames.HERE/'card.json',FRAMES)['full']
    need(list(map(pin,views))==[t.panel.PILOT,text.f.VIEWS],'camera/physics roster drift')
    directory = t.panel.CONTROL
    rows = read(directory/'pilot.json.gz')
    need(pin(rows)==t.panel.SEALED,'different pilot archive')
    pilot = physical(checked(t.reference.report('pilot',t.panel.PILOT,rows),directory/'pilot-card.json',PILOT))
    # This re-executes the complete 324 and 319 remainder checks, including the frozen text choices.
    swaps = checked(exchange.build(),exchange.HERE/'exchange.json',EXCHANGE)
    rule = read(text.HERE/'transfer.json')
    rest = read(directory/'rest-card.json')
    need(pin(rule)==exchange.PARENT==swaps['source'] and pin(rest)==text.CARD==rule['control_report'] and
         rest['evidence']['ledger']==text.CONTROLS==swaps['physical'],'different baseline or controls')
    tx = channel.verify(*(read(channel.HERE/k) for k in ('plan.json.gz','receipts.json.gz','card.json')))
    methods = {name:motion(r,pilot) for name,r in tx['results'].items()}
    comparison = {m:{kind:{key:r[key] for key in ('n','original','exchanged','gain','loss')}
                     for kind,r in row.items()} for m,row in swaps['all']['outcomes'].items()}
    self_test = checked(smoke.verify(t.archive(smoke.HERE/'stops.json.gz'),pin(smoke.plan()),STOP_LEDGER),
                        smoke.HERE/'card.json',STOP_CARD)
    need(self_test['model'] is False and self_test['score'] is None,'self-test is not a participant')
    return dict(schema=VERSION,role='controls',score=None,model_calls=0,
                host_self_test=dict(report=STOP_CARD,**self_test),
                camera=dict(report=FRAMES,**camera),
                pilot=dict(physical=pilot,transmission=dict(report=channel.HOST,ledger=tx['ledger'],
                           assignments=tx['assignments'],new_episodes=tx['new_episodes'],modes=methods)),
                remainder=dict(physical=physical(rest),text=dict(report=exchange.PARENT,**rule['groups']['all']),
                               exchange=dict(report=EXCHANGE,retries=swaps['all']['retries'],outcomes=comparison)))


def describe_controls(report):
    yield 'Controls only | no model, no participant score | do not pool panels'
    cam = report['camera']
    late = cam['versus_handback']['260']
    total = late['all']
    yield (f"Camera: {cam['repeated_dual_reads']} verified same-tick pairs. {late['age_ms']} ms old: "
           f"same label {late['same_label']['n']}/{total['n']}, identical front/wrist "
           f"{total['same_front']}/{total['n']} and {total['same_wrist']}/{total['n']}.")
    for field in ('agentview','robot0_eye_in_hand'):
        counts = total[field]
        yield f"  {field}: changed {counts['changed']}/{counts['pixels']} pixels"
    for name in ('pilot','remainder'):
        panel = report[name]
        e = panel['physical']
        yield (f"{name}: {e['starts']} resets, {e['physical']} physical paths, "
               f"{e['intent_references']} instruction/start positions; B target as requested")
        for metric in METRICS:
            pairs = e['opportunities']['pairs']['fixed_goal'][metric]
            yield f"  {metric}: switch required {pairs['must_switch']}/{pairs['pairs']} same-instruction pairs"
            if name=='pilot':
                for level,mode in panel['transmission']['modes'].items():
                    r = mode['outcomes'][metric]
                    order = mode['order']
                    counts = lambda k: ','.join(str(r[k][v]) for v in order)
                    yield (f"    {level} [{','.join(order)}] fixed-label control: finished /{mode['positions']} "
                           f"[{counts('completed')}]; switch required /{r['pairs']} [{counts('required')}]")
            else:
                rules = panel['text']['outcomes'][metric]['rules']
                alt = panel['exchange']['outcomes'][metric]['positions']
                positions = ', '.join(f"{k} {rules[k]['positions']['passed']}" for k in ('wait','retry','text'))
                req = rules['text']['required']
                yield (f"    finished /{alt['n']}: {positions}; text both on required {req['passed']}/{req['n']}; "
                       f"same {panel['exchange']['retries']} retries, exchanged {alt['exchanged']} "
                       f"(+{alt['gain']}/-{alt['loss']})")
    test = report['host_self_test']
    g = test['grants']
    yield (f"Host stop test (separate): {g['positions']} positions, {g['returned_on_tick']}/{g['issued']} on time, "
           f"{g['unissued_after_invalid']} never issued; {test['ticks']} ticks, {test['simulated_seconds']} simulated s")


def verify(report,path):
    stored = json.loads(path.read_bytes(),object_pairs_hook=wire.strict_object)
    need(pin(report)==pin(stored),'different report')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='role',required=True)
    ctrl = sub.add_parser('controls',help='recount the public controls, including the host stop test')
    entry = sub.add_parser('participant',help='audit a sealed four-table participant pilot')
    for cmd in (ctrl,entry):
        cmd.add_argument('--json',action='store_true',help='write the complete JSON report to stdout')
        cmd.add_argument('--verify',type=Path,help='also check a saved JSON report')
    entry.add_argument('--ledger',type=Path,required=True)
    entry.add_argument('--plan',required=True,help='previously registered plan SHA-256')
    entry.add_argument('--seal',required=True,help='independently recorded final host SHA-256')
    entry.add_argument('--worker',type=Path)
    entry.add_argument('--worker-seal')
    args = cli.parse_args()
    if args.role=='controls':
        result = controls()
        lines = describe_controls
    else:
        if (args.worker is None)!=(args.worker_seal is None):
            cli.error('provide --worker and --worker-seal together')
        sidecar = t.archive(args.worker) if args.worker is not None else None
        if args.worker is not None:
            need(type(sidecar) is dict,'invalid worker archive')
        result = participant(t.archive(args.ledger),args.plan,args.seal,sidecar,args.worker_seal)
        lines = describe_participant
    if args.verify is not None:
        verify(result,args.verify)
    if args.json:
        print(wire.encode(result).decode())
    else:
        print(*lines(result),'Report SHA-256: '+pin(result),sep='\n')


if __name__=='__main__':
    main()
