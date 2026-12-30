"""Project a verified 301 or 305 live ledger into a single participant card. No inference."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import vla_diag_rua_fresh as fresh
from vla_diag_rua_fresh import need, pin, v1
from vla_diag_rua_named_skills import handbacks

SCHEMA = 'rua-live-participant-card-v1'
SELFTEST = {
    v1.SCHEMA:(v1.HERE,'fbabcd61b665dd3a76730a177f88319d8c7655dfdf041117022ff5a2c30c66f8',
                '60f897387bfe4eb50eb0ce9b60b162fef7a7db386192b01823de7cff4ab58543'),
    fresh.PROFILE:(fresh.HERE,'e6b331a51c0f01b678f74b1e5fe750450047185d0b876a51fa9a38a776728fa3',
                   '9123856a1fae44d7420c1f741530f25d8bc9a2c095718d921c1cb57ebf1c62c4')}
ENDPOINTS = ('strict','witnessed','low_impact')


def stats(values):
    xs = sorted(values)
    n = len(xs)
    if not n:
        return None
    need(all(type(x) is int for x in xs),'expected integer durations')
    return dict(n=n,total=sum(xs),median=median(xs),p95=xs[(95*n-1)//100])


def clocks(rows,profile):
    """Reconcile each individual trial *before* aggregating. Medians are not additive."""
    need(profile in SELFTEST and rows,'unknown camera profile or empty panel')
    instrumented = profile==fresh.PROFILE
    timing,stages = [],{280:[],560:[]}
    for row in rows:
        doc = row['receipt']
        need(('camera' in row)==instrumented,'camera fields belong to a different host')
        close = None
        if instrumented:
            fresh.verify_camera(row)
            close = row['camera']['close_ns']
        decisions = doc['decisions']
        need(1<=len(decisions)<=2,'invalid decision count')
        for j,d in enumerate(decisions):
            tick = 280*(j+1)
            need(type(d['tick']) is int and d['tick']==tick,'wrong decision time')
            item = dict(camera=d['camera_ns'],blocked=d['wait_ns'],
                        decision_other=d['ready_ns']-d['camera_ns']-d['wait_ns'])
            if instrumented:
                reads = row['camera']['productions'][2*j:2*j+2]
                item.update(production_1=reads[0]['ns'],production_2=reads[1]['ns'],
                            camera_other=item['camera']-sum(p['ns'] for p in reads))
            need(all(type(x) is int and x>=0 for x in item.values()) and min(item['camera'],item['blocked'])>0,
                 'overlapping or invalid decision charges')
            stages[tick].append(item)
        grants = doc['returns']
        sim = doc['simulated_us']*1000
        wall = doc['wall_ns']
        need(sim==row['replay']['ticks']*50_000_000==len(grants)*14_000_000_000,'clock drift')
        blocks = sum(x['elapsed_ns'] for x in grants)
        camera = sum(d['camera_ns'] for d in decisions)
        wait = sum(d['wait_ns'] for d in decisions)
        ready = sum(d['ready_ns'] for d in decisions)
        components = dict(blocks=blocks,camera=camera,blocked=wait,decision_other=ready-camera-wait,
                          control_other=wall-blocks-ready)
        elapsed = row['elapsed_ns']
        outer = dict(reset=row['reset_ns'],control=wall,judge=doc['judge_ns'])
        if instrumented:
            outer['renderer_close'] = close
        outer['outside_other'] = elapsed-sum(outer.values())
        need(all(type(v) is int and v>=0 for v in (*components.values(),*outer.values())) and
             sum(components.values())==wall and sum(outer.values())==elapsed,'overlapping or invalid clock charges')
        timing.append(dict(sim=sim,wall_minus_sim=wall-sim,elapsed=elapsed,**components,**outer))
    def describe(records,keys):
        return {k:stats(x[k] for x in records) for k in keys}
    details = {}
    for tick,records in stages.items():
        charges = describe(records,['camera','blocked','decision_other'])
        detail = describe(records,['production_1','production_2','camera_other']) if instrumented else None
        details[str(tick)] = dict(questions=len(records),charges=charges,inside_camera=detail)
    outer = describe(timing,['reset','control','judge','outside_other'])
    outer['renderer_close'] = stats(x['renderer_close'] for x in timing) if instrumented else None
    return dict(unit='ns',aggregation='per-trial, not batch elapsed',elapsed=stats(x['elapsed'] for x in timing),
                simulated=stats(x['sim'] for x in timing),wall_minus_sim=stats(x['wall_minus_sim'] for x in timing),
                inside_elapsed=outer,inside_control=describe(timing,['blocks','camera','blocked','decision_other','control_other']),
                by_return=details,
                renderer_instances=len(rows) if instrumented else None,
                measured_pair_productions=sum(len(r['camera']['productions']) for r in rows) if instrumented else None,
                measured_pixel_hits=0 if instrumented else None,model_compute=None)


def fraction(yes,n):
    need(type(n) is type(yes) is int and 0<=yes<=n,'wrong denominator')
    return dict(yes=yes,n=n,rate=yes/n if n else None)


def diagnosis(score):
    if score is None:
        return None
    t,groups = score['total'],score['by_state']
    n = t['n']
    ready,wrong = groups['ready'],groups['wrong_bin']
    need(n==4*score['starts']==2*score['pairs']==sum(s['n'] for s in groups.values()),'incomplete paired data')
    outcomes = {}
    for k in ENDPOINTS:
        paired = score['paired'][k]
        outcomes[k] = dict(overall=fraction(t[k],n),
            same_instruction_both_dispatches=fraction(paired['same_instruction_both_starts'],score['pairs']),
            same_dispatch_both_instructions=fraction(paired['same_prefix_both_instructions'],score['pairs']),
            all_four=fraction(paired['all_four'],score['starts']),
            rescued_at_requested_destination=fraction(t['rescued_'+k],t['rescuable_'+k]),
            retry_gain_at_chosen_destination=t['retry_gain_'+k],
            retry_loss_at_chosen_destination=t['retry_loss_'+k])
    decisions = dict(retry=fraction(t['retry'],n),retry_when_ready=fraction(ready['retry'],ready['n']),
                     retry_when_wrong=fraction(wrong['retry'],wrong['n']),
                     unresolved=n-ready['n']-wrong['n'],second_destination=fraction(t['second_ok'],n),
                     second_asked=t['second_asked'])
    return dict(resets=score['starts'],decisions=decisions,outcomes=outcomes,
                strict_without_witness=t['strict_not_witnessed'],lost_after_joint_completion=fraction(t['lost'],t['ever']))


def card(ledger,lock):
    plan = ledger['plan']
    profile = plan['schema']
    need(profile in SELFTEST and pin(plan)==lock,'unknown profile or untrusted plan')
    # Keep the original host as the authority for the variant, all grants and physical receipts.
    result = (fresh if profile==fresh.PROFILE else v1).score(ledger,lock)
    rows = ledger['records']
    control = handbacks(rows)
    timing = clocks(rows,profile)
    scores = diagnosis(result['score'])
    need((scores is None)==(plan['panel']=='selftest') and result['grants']==control['issued'] and
         result['questions']==sum(x['questions'] for x in timing['by_return'].values()) and
         result['ticks']==280*control['issued'] and result['positions']==control['positions'] and
         result['timing']['control_wall']==timing['inside_elapsed']['control'] and
         result['timing']['wait_ns']==timing['inside_control']['blocked'] and
         result['timing']['camera_ns']==timing['inside_control']['camera'],'card is not a projection of host result')
    return dict(schema=SCHEMA,profile=profile,panel=plan['panel'],plan=lock,records=ledger['digest'],
                participant=None if scores is None else plan['identity'],verified_host_report=pin(result),
                control=control,timing=timing,score=scores)


def example():
    rows = []
    for folder,plan,digest in SELFTEST.values():
        ledger = v1.read(folder/'selftest.json')
        need(pin(ledger)==digest,'published self-test changed')
        rows.append(card(ledger,plan))
    return rows


def render(doc):
    """One screen for a human reader. The JSON remains the full audit record."""
    c,t,s = doc['control'],doc['timing'],doc['score']
    def ratio(item):
        return f"{item['yes']}/{item['n']}" if item['n'] else 'N/A (n=0)'
    def seconds(record):
        return 'N/A' if record is None else f"{record['median']/1e9:.3f} s"
    lines = [f"{doc['profile']} | {doc['panel']} | {c['positions']} positions",
             f"On-tick returns {c['returned_on_tick']}/{c['issued']} | blocks not sent after invalid answer: "
             f"{c['unissued_after_invalid']} | complete paths {c['complete_paths']}/{c['positions']}"]
    if s is None:
        lines.append('Host self-test only. No participant score.')
    else:
        d = s['decisions']
        lines.append(f"Retry when ready {ratio(d['retry_when_ready'])} | when wrong {ratio(d['retry_when_wrong'])} | "
                     f"second destination correct {ratio(d['second_destination'])}")
        for label,data in s['outcomes'].items():
            lines.append(f"{label}: {ratio(data['overall'])} | both dispatches "
                         f"{ratio(data['same_instruction_both_dispatches'])} | rescues (requested destination) "
                         f"{ratio(data['rescued_at_requested_destination'])} | retry gains/losses (chosen destination) "
                         f"{data['retry_gain_at_chosen_destination']}/{data['retry_loss_at_chosen_destination']}")
    lines.append(f"Trial medians: control {seconds(t['inside_elapsed']['control'])} | simulation {seconds(t['simulated'])} | "
                 f"paired difference {seconds(t['wall_minus_sim'])}")
    lines.append(f"Within control: camera {seconds(t['inside_control']['camera'])} | host blocked "
                 f"{seconds(t['inside_control']['blocked'])} (not pure inference)")
    for tick,part in t['by_return'].items():
        lines.append(f"At {tick} ({part['questions']} questions): camera {seconds(part['charges']['camera'])} | "
                     f"host blocked {seconds(part['charges']['blocked'])}")
    return '\n'.join(lines)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    selector = cli.add_mutually_exclusive_group(required=True)
    selector.add_argument('--example',action='store_true',help='read two sealed host self-tests; no model score')
    selector.add_argument('--ledger',type=Path,help='canonical ledger.json, not a summary')
    cli.add_argument('--plan',help='digest recorded independently at freeze')
    cli.add_argument('--text',action='store_true',help='brief summary instead of JSON')
    args = cli.parse_args()
    if (args.plan is None)!=args.example:
        cli.error('supply --plan only and always with --ledger')
    items = example() if args.example else [card(v1.read(args.ledger),args.plan)]
    if args.text:
        print('\n\n'.join(map(render,items)))
    else:
        print(json.dumps(items if args.example else items[0],indent=2,sort_keys=True,allow_nan=False))
