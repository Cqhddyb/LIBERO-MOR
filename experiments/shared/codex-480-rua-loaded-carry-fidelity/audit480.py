"""Recount all three physical routes. No weights, simulator, tapes or images are needed."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from bank480 import HERE, PANEL, ROUTES, VERSION, canonical, carry, digest, need, read, valid, verify_plan
import vla_diag_rua_matched_delivery as delivery
import vla_diag_rua_load_window as window


def check_delivery(x,unit,mode):
    seq = unit['blocks']
    trace = unit['trace']
    writers = ['direct']*28 if mode=='direct' else ['skill']*14+['direct']*14
    spec = x['endpoint' if mode=='endpoint' else 'full']
    need([b['writer'] for b in trace['blocks']]==writers and len(seq)==28 and
         trace['commands']==spec['commands'] and seq[14]['applied']==spec['switch_block'] and
         seq[14]['axes']==spec['switch_axes'] and seq[14]['grip']==x['grip'], 'wrong band, owner or delivery')


def paired_change(h,e,role):
    cmp = delivery.divergence(h,e,10,role)
    a,b = h['blocks'],e['blocks']
    c = cmp['change']
    need(c is not None and c['at']==140 and c['shared_prefix'] and c['axes'] and not c['grip'] and
         c['on_switch']==[True,True] and c['held_before'][0]==c['held_before'][1] and
         cmp['first_block_at']['writer'] is None and [v['grip'] for v in a]==[v['grip'] for v in b] and
         [i for i in range(28) if a[i]['axes']!=b[i]['axes']]==[14], 'not an isolated matched change')
    return cmp


def outcome(unit,row):
    g = row['grade']
    events = window.events(unit['record']['signals'],row['role'],unit['trace']['blocks'],10)
    last = row['handbacks'][-1]
    need(len(row['handbacks'])==14 and last['end']==140 and last['next']=='direct' and
         len(events)==int(last['loaded']) and all(e['last_skill_tick']==140 and e['observed']==10 and
         e['censored'] is None for e in events), 'incomplete switch window')
    return dict(window=events[0] if events else None,grasped=bool(g['grips']),
                held=any(x['held'] is not None for x in g['grips']),back=any(x['back'] is not None for x in g['grips']),
                lowered=g['first_lowered'] is not None,**{k:g[k] for k in
                ('strict','tolerant','nominal20','final20','first_done','lost_after_done','regrasp','other_ticks',
                 'outside_ticks','high_loss_ticks','forward_um','longest_dwell')})


def counts(items):
    out = {}
    for key in ('strict','tolerant','nominal20','grasped','held','back','lowered','final20','lost_after_done'):
        bits = [(r['hybrid'][key],r['endpoint'][key]) for r in items]
        out[key] = dict(both=bits.count((True,True)),neither=bits.count((False,False)),
                        full_only=bits.count((True,False)),endpoint_only=bits.count((False,True)))
    modes = {}
    for k in ('hybrid','endpoint'):
        obs = [r[k] for r in items]
        modes[k] = dict(post_switch=window.summary([x['window'] for x in obs if x['window']]),
                        peak_um=[x['forward_um'] for x in obs],dwell_ticks=[x['longest_dwell'] for x in obs])
    return dict(n=len(items),pairs=out,profiles=modes)


def audit(reg,ev,seals):
    cat = carry.catalog()
    verify_plan(cat,reg)
    need(set(ev)==set(seals)==set(ROUTES) and len(set(seals.values()))==3,'missing or duplicate arm')
    sides = {k:(p,digest(p),ev[k],seals[k]) for k,p in reg['plans'].items()}
    results = {k:carry.verify(cat,*sides[k]) for k in ROUTES}
    same = delivery.compare(sides['direct'],sides['hybrid'])
    changed = delivery.compare(sides['hybrid'],sides['endpoint'])
    s = same['summary']
    need(s['authority_differs']==s['same_except_authority_and_time']==s['requests']==8 and
         same['same_config'] and changed['same_config'] and changed['summary']['matched_changes']==8,
         'incomplete transport comparison')
    items = []
    for i,x in enumerate(reg['rows']):
        u = {k:ev[k]['units'][i] for k in ROUTES}
        rows = {k:results[k]['rows'][i] for k in ROUTES}
        for k in ROUTES:
            need(u[k]['record']['binding']['request']==x['request'],'wrong task')
            check_delivery(x,u[k],k)
        need(rows['direct']['grade']==rows['hybrid']['grade'] and u['direct']['blocks']==u['hybrid']['blocks'],
             'writer-only contrast failed')
        change = paired_change(u['hybrid'],u['endpoint'],x['role'])
        modes = {k:outcome(u[k],rows[k]) for k in ('hybrid','endpoint')}
        loaded = change['change']['loaded_switch']
        need(all((v['window'] is not None)==loaded for v in modes.values()) and
             change['change']==changed['rows'][i]['change'], 'disagreement over matched load')
        items.append(dict(start=x['index'],role=x['role'],loaded=loaded,first_signal_tick=change['first_signal_tick'],**modes))
    return dict(panel=PANEL,version=VERSION,clock='lockstep',calibration_only=True,policy_score=None,
                release=digest(reg),seals=seals,comparisons=[digest(same),digest(changed)],
                writer_parity=s['same_except_authority_and_time'],starts=2,requests=8,runs=24,replays=24,
                transport={k:r['transport'] for k,r in results.items()},outcomes={k:r['card'] for k,r in results.items()},
                all_requests=counts(items),loaded=counts([r for r in items if r['loaded']]),rows=items)


def example():
    reg,stored = read(HERE/'release.json'),read(HERE/'report.json')
    ev = {k:carry.ref.ref.read(HERE/(k+'.json.gz')) for k in ROUTES}
    actual = audit(reg,ev,stored['seals'])
    need(canonical(actual)==canonical(stored),'different report')
    return actual


def text_card(doc):
    g = doc['loaded']
    lines = ['Known-skill interface calibration | 2 starts, 8 requests, 24 runs + 24 replays. Not a policy score.',
             f"Writer-only delivery matches: {doc['writer_parity']}/8. Both Hybrid paths loaded at switch: {g['n']}/8."]
    for k in ROUTES:
        a,t = doc['outcomes'][k],doc['transport'][k]
        e = a['episodes']
        lines.append(f"{k}: strict {e['strict']}/8, tolerant {e['tolerant']}/8, nominal {e['nominal20']}/8; "
                     f"grants returned {a['returned']}, switches {a['next_direct']}. "
                     f"RGB requests/renders/reuses {t['reads']}/{t['captures']}/{t['hits']}.")
    if g['n']:
        for k,v in g['profiles'].items():
            w = v['post_switch']
            lines.append(f"{k} loaded: high loss in 10 ticks {w['high_loss']}/{w['observed']}; "
                         f"peak forward mm {min(v['peak_um'])/1000:.3f}-{max(v['peak_um'])/1000:.3f}; "
                         f"longest dwell ticks {min(v['dwell_ticks'])}-{max(v['dwell_ticks'])}.")
        lines.append(f"Loaded strict pairs (hybrid vs endpoint): {g['pairs']['strict']}")
    else:
        lines.append('Loaded comparison: n/a (no opportunities).')
    return '\n'.join(lines)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--expect',required=True)
    cli.add_argument('--text',action='store_true')
    args=cli.parse_args()
    doc=example()
    need(valid(args.expect) and digest(doc)==args.expect,'incorrect external report digest')
    print(text_card(doc) if args.text else canonical(doc))
