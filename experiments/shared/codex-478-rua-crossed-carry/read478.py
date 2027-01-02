"""Recount a complete crossed-carry phase from released receipts. No model, simulator or images."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import parity478 as paired
from fit478 import HERE, STAGES, canonical, carry, digest, need, read, valid
import vla_diag_rua_matched_delivery as delivery

ROUTES = ('direct','hybrid')


def phase_report(cat, fit, phase, parent, reg, docs, proof):
    need(reg['phase']==phase and reg['previous']==parent and set(docs)==set(ROUTES), 'wrong phase or missing route')
    seals = {k:digest(v) for k,v in docs.items()}
    checked = paired.audit(cat,fit,reg,docs,seals)
    need(canonical(checked[0])==canonical(proof), 'changed route or phase proof')
    sides = [(p,digest(p),docs[k],seals[k]) for k in ROUTES for p in [reg['plans'][k]]]
    diff = delivery.compare(*sides)
    match = diff['summary']
    n = len(checked[0]['pairs'])
    need(diff['same_config'] and diff['reports']==[proof['reports'][k] for k in ROUTES] and
         match['requests']==match['authority_differs']==match['same_except_authority_and_time']==n and
         match['changed_commands']==0 and all(x['first_block_at']['writer']==0 for x in diff['rows']),
         'independent matched-delivery check failed')
    return checked


def accounting(summary):
    n = summary['matched_requests']
    need(2*n==summary['actual_episodes'] and 4*summary['starts']==n, 'unpaired executions')
    for k in ROUTES:
        t,r = summary['transport'][k],summary['outcomes'][k]
        d = n if k=='hybrid' else 0
        need(t['blocks']==28*n and t['reads']==56*n+28*d and t['captures']==56*n and t['hits']==28*d and
             t['delegated']==t['returned']==t['actionable']==r['returned']==14*d and
             t['switch_to_direct']==r['next_direct']==d and 0<=r['not_loaded_next']<=r['loaded_takeovers']<=d,
             'bad camera, grant or transfer denominator')
        need(t['sim_ns']==14_000_000_000*n and t['wait_ns']==t['upper_ns']+t['skill_ns'] and
             t['wall_ns']==t['camera_ns']+t['wait_ns']+t['other_ns']==t['sim_ns']+t['wall_minus_sim_ns'],
             'inconsistent clocks')
    for metric in ('matrix','episodes','all_four','meanings_any','meanings_all'):
        need(summary['outcomes']['direct'][metric]==summary['outcomes']['hybrid'][metric], 'judges disagree')


def recount(through, expected):
    need(through in STAGES and valid(expected), 'full summary digest required')
    cat, fit = carry.catalog(), read(HERE/'fit.json')
    accepted, starts = [], []
    for phase in STAGES:
        reg,proof = [read(HERE/f'{phase}.{tag}.json') for tag in ('release','proof')]
        docs = {k:carry.ref.ref.read(HERE/f'{phase}.{k}.json.gz') for k in ROUTES}
        parent = digest(accepted[-1][0]) if accepted else None
        checked = phase_report(cat,fit,phase,parent,reg,docs,proof)
        accepted.append(checked)
        summary = paired.summary(accepted)
        accounting(summary)
        need(canonical(summary)==canonical(read(HERE/f'{phase}.summary.json')), 'stored counts disagree')
        for i in STAGES[phase]:
            rows = [r for r in checked[1]['hybrid']['rows'] if r['quartet']==f'475-{i:02d}']
            item, = [r for r in proof['pairs'] if r['start']==i and r['role']==0]
            s = carry.summarize(rows)
            starts.append(dict(start=i,first=reg['order'][0],layout_correct=item['correct'],
                               loaded=s['loaded_takeovers'],completed=[r['grade']['completed'] for r in rows],
                               **s['episodes']))
        if phase==through:
            break
    need(digest(summary)==expected,'unexpected summary seal')
    return dict(panel='crossed-carry',clock='lockstep',certified=False,through=through,
                seal=expected,by_start=starts,summary=summary)


def example():
    return recount('rest','73ea4d6bcf14912183a09f8237cb6b8cb41974148fe023aef9f972b0f8d39781')


def text_card(card):
    s = card['summary']
    n = s['matched_requests']
    a = s['outcomes']['hybrid']
    e = a['episodes']
    loaded = a['loaded_takeovers']
    loss = f"{a['not_loaded_next']}/{loaded}" if loaded else 'n/a (no loaded switches)'
    lines = [f"One fitted controller | {s['starts']} starts, {n} paired requests, {2*n} runs + {2*n} replays.",
             f"Different writers, identical observations, commands, physics and grades: {n}/{n}.",
             f"Correct layout {s['correct_layout']}/{s['starts']}; grasped {e['grasped']}/{n}, strict {e['strict']}/{n}, "
             f"tolerant {e['tolerant']}/{n}, nominal {e['nominal20']}/{n}; all four {a['all_four']}/{a['quartets']}.",
             f"Hybrid: {a['returned']} grant returns; {a['next_direct']} switches, {loaded} loaded. "
             f"No longer loaded on next tick: {loss}."]
    for name in ROUTES:
        t = s['transport'][name]
        lines.append(f"{name}: RGB requests/renders/reuses {t['reads']}/{t['captures']}/{t['hits']}; "
                     f"sim {t['sim_ns']/1e9:.1f} s, wall {t['wall_ns']/1e9:.3f} s, "
                     f"incl. calls {t['wait_ns']/1e9:.3f} s and camera {t['camera_ns']/1e9:.3f} s.")
    lines.append('Lockstep totals, not deployment speed. New inventory/surface pairings only for this fitted actor.')
    return '\n'.join(lines)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--through', choices=STAGES, required=True)
    cli.add_argument('--expect', required=True)
    cli.add_argument('--text',action='store_true')
    args=cli.parse_args()
    out=recount(args.through,args.expect)
    print(text_card(out) if args.text else canonical(out))
