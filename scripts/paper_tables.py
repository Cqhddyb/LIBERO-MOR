"""TeX rows, plots and prose scalars from the reconstructed evidence, not screenshots."""
from __future__ import annotations

NAMES = ['OpenVLA-OFT', r'$\pi_{0.5}$', 'UniVLA', 'GR00T-N1.7', 'CogACT', r'$\pi_0$-FAST',
         'SmolVLA', 'INTACT-zero', 'TBD-VLA', 'MolmoAct2']
ARMS = ['Base', 'Replay (R0)', 'R1 language', 'R2 swap', 'R3 drop', 'C1 trimmed swap',
        'C2 full drop', 'C3 joint', 'C4 expert only', 'Drop 6.25', 'Drop 12.5', 'Swap 6.25', 'Joint 12.5']


def row(*values):
    return ' & '.join(map(str, values)) + r' \\'


def render(d):
    out = {}

    def put(name, lines):
        out['paper/generated/'+name+'.tex'] = ('\n'.join(lines)+'\n').encode()

    h, c, models = d['historical'], d['calibration'], d['models']
    m, t = models['molmoact2_libero'], models['tbdvla']
    values = dict(originalRate=f"{100*h['original']/(2*h['n_per_cell']):.2f}",
                  contact=d['contact']['recorded_contact_match'], comparable=d['contact']['paired'],
                  agree=d['contact']['same_instance'], core=sum(r['n'] for r in models.values()), pace=sum(4*r['paired']['n'] for r in models.values()),
                  cases=h['n_per_cell'], old=h['original'], swap=h['swapped'], abba=h['abba'],
                  calN=c['n'], correct=c['released']['correct'], baseline=c['endpoint']['correct'],
                  baselineF=f"{c['endpoint']['macro_f1']:.3f}", compound=c['released']['multi'], abstain=c['released']['abstained'],
                  cpu=c['cpu'], lift=c['eligible_for_lift'], tau=f"{d['ranks']['C1_Spatial']['leave_one_suite_out_kendall_tau_b']['libero_spatial']:.3f}",
                  valid=sum(a['dual'] for a in d['repair']), gain=sum(a['gain'] for a in d['repair'][2:]),
                  keep=sum(a['retained'] for a in d['repair'][2:]),
                  calls=sum(x['calls'] for x in d['agent'].values()), waits=d['agent']['pace_budgeted_realtime']['waits'],
                  ticks=d['agent']['pace_budgeted_realtime']['ticks'])
    for tag, r in [('mol', m), ('tbd', t), ('fast', models['pi0_fast']), ('half', models['pi05'])]:
        for col in ['lockstep', 'realtime', 'lost', 'gained']:
            values[tag+col] = r['paired'][col]
        values[tag+'delta'] = f"{100*r['paired']['paired_delta']:+.1f}"
        values[tag+'ci'] = '[%+.1f,%+.1f]' % tuple(100*x for x in r['paired']['ci95'])
    for name, coord in m['context']['lockstep_to_pace'].items():
        tag = 'static' if name == 's0' else 'shift'
        values[tag+'start'], values[tag+'end'] = coord['control'], coord['intervention']
    for tag, mid in [('mol', 'molmoact2_libero'), ('tbd', 'tbdvla'), ('fast', 'pi0_fast'),
                     ('cog', 'cogact'), ('smol', 'smolvla'), ('uni', 'univla'), ('zero', 'intact_zero')]:
        r = models[mid]
        ev = r['funnel']['dynamic_slip_recovery_c3b']
        progress = r['funnel']['multi_subgoal_progress_c5b']
        for key, field in [('clean', 'Clean'), ('space', 'C1_Spatial'), ('language', 'C2_Language')]:
            if r['dims'][field]:
                values[tag+key] = r['dims'][field]['k']
        for key, probe in [('bg', 'C4a_exo_bg_ctrl'), ('target', 'C4a_exo_target_occl')]:
            values[tag+key] = r['probes'][probe]
        for key, field in [('regrasp','regrasp_given_confirmed_drop'), ('drop','confirmed_drop'),
                           ('finish','strict_complete_given_confirmed_drop')]:
            values[tag+key] = ev[field]['k']
        values[tag+'first'] = progress['subgoal1_reached']['k']
        values[tag+'next'] = progress['subgoal2_strict_given_sg1']['k']
        values[tag+'median'] = round(r['clock']['latency_p50_ms'])
        values[tag+'mixed'] = r['signatures'].get('mixed_or_partial', 0)
        values[tag+'abba'] = r['signatures'].get('ABBA', 0)
        if r['context']:
            wrist = r['context']['matched_clean_to_wrist_blackout']
            values[tag+'wristbefore'], values[tag+'wristafter'] = wrist['control'], wrist['intervention']
    for tag, index in [('replay',1), ('scripted',4), ('expert',8), ('dropdata',10)]:
        arm = d['repair'][index]
        for key, col in [('approach','e1'), ('recovery','e4'), ('clean','clean'), ('regrasp','regrasp')]:
            values[tag+key] = arm[col]
    values['halfchanged'] = models['pi05']['paired']['lost'] + models['pi05']['paired']['gained']
    values['molshort'] = m['tracks']['synthetic_100ms']
    values['mollong'] = m['tracks']['synthetic_250ms']
    put('scalars', [r'\expandafter\def\csname result'+k+r'\endcsname{'+str(x)+'}' for k, x in values.items()])
    put('layout', [row('Original', 'A / B', *h['cells'][:2], f"{h['original']}/80"),
                   row('Exchanged', 'B / A', *h['cells'][2:], f"{h['swapped']}/80")])
    put('flow', [row('Stable grasp', m['funnel']['clean_s0_funnel']['near_grasp_bilateral3']['k'], '100'),
                 row('Terminal strict', m['dims']['Clean']['k'], '100'),
                 row('Confirmed drop', m['funnel']['dynamic_slip_recovery_c3b']['confirmed_drop']['k'], '40'),
                 row('Regrasp after drop', m['funnel']['dynamic_slip_recovery_c3b']['regrasp_given_confirmed_drop']['k'], '40'),
                 row('Finish after drop', m['funnel']['dynamic_slip_recovery_c3b']['strict_complete_given_confirmed_drop']['k'], '40')])
    lines = []
    for j, method in enumerate(['released', 'endpoint']):
        for i, counts in enumerate(c[method]['matrix']):
            for k, x in enumerate(counts):
                color = ('pine' if i == k else 'rust') if x else 'pale'
                lines.append(r'\tile{%s}{%s}{%s}{%s}' % (j*11+k, -i, color, x or ''))
    put('confusion', lines)
    main, signature, intervals, forest, clock, events, stability = [], [], [], [], [], [], []
    timings = []
    for i, (name, (mid, r)) in enumerate(zip(NAMES, models.items())):
        dims, q, k = r['dims'], r['paired'], r['tracks']
        fractions = ['NC' if not x else f"{x['k']}/{x['n']}" for x in dims.values()]
        main.append(row(name, *fractions, f"{q['lockstep']}/39", f"{q['realtime']}/39"))
        ci = ['NC' if not x else r'$[%d,%d]$' % tuple(round(100*z) for z in x['ci95']) for x in dims.values()]
        intervals.append(row(name, *ci))
        p, sig = r['probes'], r['signatures']
        heat = [r'\heat{%d}{%d}' % (4*sig.get(key, 0), sig.get(key, 0)) if sig else 'NC'
                for key in ['ABAB', 'ABBA', 'AABB']]
        other = sum(v for x, v in sig.items() if x not in ('ABAB', 'ABBA', 'AABB')) if sig else 'NC'
        signature.append(row(name, *heat, other, p['C4a_exo_bg_ctrl'], p['C4a_exo_target_occl'],
                             *[p[x] if p[x] is not None else 'NC' for x in ('C4b_wrist_blackout', 'C4c_proprio_offset')]))
        forest.append(r'\effect{%s}{%d}{%.4f}{%.4f}{%.4f}{%+.1f}{%d}{%d}' %
                      (name, -i, 100*q['ci95'][0], 100*q['ci95'][1], 100*q['paired_delta'],
                       100*q['paired_delta'], q['lost'], q['gained']))
        cl = r['clock']
        dep = cl['hardware_and_deployment']
        clock.append(row(name, '%s/%s' % (dep['native_chunk_size'], dep['replan_horizon']),
                         *[k[x] for x in ('lockstep','synthetic_100ms','synthetic_250ms','pace_budgeted_realtime')],
                         f"{cl['latency_p50_ms']:.1f}", f"{cl['latency_p95_ms']:.1f}",
                         f"{cl['rtf']:.2f}", f"{100*cl['queue_starvation_rate']:.1f}"))
        timings.append(row(name, f"{cl['latency_max_ms']:.1f}", f"{100*cl['frac_over_100ms']:.1f}",
                           f"{100*cl['frac_over_250ms']:.1f}", f"{cl['mean_observation_age_ms']:.1f}",
                           *['--' if cl[key] is None else f'{cl[key]:.1f}' for key in
                             ('recovery_reaction_time_lockstep_ms','recovery_reaction_time_realtime_ms')]))
        ev = r['funnel']['dynamic_slip_recovery_c3b']
        sg = r['funnel']['multi_subgoal_progress_c5b']
        events.append(row(name, r['old_goal'] if r['old_goal'] is not None else 'NC',
                          ev['triggered']['k'], ev['confirmed_drop']['k'], ev['regrasp_given_confirmed_drop']['k'],
                          ev['strict_complete_given_confirmed_drop']['k'], ev['strict_complete_all_denominator']['k'],
                          sg['subgoal1_reached']['k'], sg['subgoal2_strict_given_sg1']['k']))
    for label, x in zip(['Clean','C1','C2','C3','C4','C5'], [d['ranks'][k] for k in m['dims']]):
        stability.append(row(label, x['n_ranked_models'], *['%.3f' % x['leave_one_suite_out_kendall_tau_b'][s]
                             for s in ('libero_spatial','libero_object','libero_goal','libero_10')]))
    for name, data in [('main', main), ('signature', signature), ('forest', forest), ('clock', clock),
                       ('events', events), ('intervals', intervals), ('stability', stability)]:
        put(name, data)
    arms = []
    for i, (name, arm) in enumerate(zip(ARMS, d['repair'])):
        if i in (2, 5, 9):
            arms.append(r'\midrule')
        arms.append(row(name, *[arm[k] for k in ('clean','e0','e1','e4','regrasp','other')],
                        *['--' if i < 2 else 'yes' if arm[k] else 'no' for k in ('retained','gain','dual')]))
    put('arms', arms)
    put('timings', timings)
    return out
