"""One entry for Atlas continuous Direct/Hybrid policies. Start with `example` (CPU only)."""
import argparse
from contextlib import contextmanager
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

SCRIPTS = Path(__file__).resolve().parent
SHARED = SCRIPTS.parent/'experiments/shared'
sys.path.insert(0,str(SCRIPTS))
import vla_diag_contact_host as contacts
import vla_diag_pair_host as pairs
import vla_diag_rua_lift as lift
import vla_diag_rua_carry as carry
import vla_diag_rua_load_window as load_window
from vla_diag_pair_host import canonical, digest, need, read, save, source

PROBE = '184d649ed14f4f8a04f5149859f8bacd47eb80b1c13d722a04f208e9c2d40376'
# Existing cross-judgment and coverage tools only support the original two native schemas.
HOSTS = {'contacts':contacts, 'pairs':pairs}
CLI_HOSTS = {**HOSTS, 'lift':lift, 'carry':carry}
EXAMPLES = {
    'contacts': ('codex-412-atlas-contact-hybrid-host/transport',
                 'e1e2827af50137c70ede700c669c83fa9f2339113c1fc488d29e4ccede9935d5',
                 '4fa16395f661a7c794c1eedf9428f8fde9dffaae33624a1ece4dbdaa3d5ef200'),
    'pairs': ('codex-403-atlas-paired-hybrid-host/pilot',
              '0e8287b22194b68f17f2beb919c6affdfd7333b88b0efda5e1e1a89afd4fd361',
              'ca94c868f5d7f7e5fd59e3c3d93f213551012b8e0a283f9d38b2943e1b082f32')}


@contextmanager
def archive402(archive=None):
    if archive is not None:
        yield archive
        return
    # Rebuild from Git with the same reader. Never execute user-provided archive contents.
    import bundle402
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'pairs.zip'
        path.write_bytes(bundle402.payload()[0])
        yield path


def catalog(panel,archive=None):
    if panel in ('contacts','lift','carry'):
        need(archive is None,'--pairs-zip is only valid for pairs')
        return CLI_HOSTS[panel].catalog()
    need(panel=='pairs','unknown panel')
    with archive402(archive) as path:
        return pairs.catalog(path)


LIVE_REPORT = 'fde44eba7d86b084d179bdcc56714b1172ca921f8f74b104ed11cf8f20273222'


def live_example(archive=None,output=None):
    """Verify measured in-loop decisions, not a new panel or an inference endpoint."""
    sys.path.insert(0,str(SHARED/'codex-413-rua-live-takeover'))
    import live413
    with archive402(archive) as path:
        data = live413.locked(path)
        parts = [live413.check(data,k) for k in ('pilot','rest')]
    report = live413.summarize([r for part in parts for r in part['rows']])
    need(digest(report)==LIVE_REPORT,'live result differs from the independent release')
    if output:
        save(output,report)
    return dict(panel='live',example=True,clock='lockstep',certified=False,
                protocol=data[1]['config']['version'],pin=digest(data[1]),report_sha256=LIVE_REPORT,
                notice='Qwen3-VL-8B-Instruct | One progress judgment per episode. Not real-time Pace.',
                outcomes={k:report[k] for k in ('starts','requests','episodes','stats','by_statement',
                                               'paired_decision','paired_completion')},
                exchange=report['exchange'],transport=report['transport'])


SENSOR_REPORT = '8040eef4a37ac1c2ae73664bc2424e34e8b178478d07fce16c39a6468359ce43'


def sensor_example(archive=None,output=None):
    """One measured live panel and three sets of decisions. None of these examples may actuate."""
    sys.path.insert(0,str(SHARED/'codex-415-rua-live-sensor-controls'))
    import sensors415 as s
    with archive402(archive) as path:
        spec,subjects,jobs = s.locked(path)
    release = read(s.HERE/'release.json')
    need(release==s.authorize(spec,release['issuer']) and spec['prior']==LIVE_REPORT, 'sensor release mismatch')
    ledger,report = s.measured(spec,subjects,jobs,read(s.HERE/'turns.json'))
    need(canonical(ledger)==canonical(read(s.HERE/'ledger.json')) and digest(report)==SENSOR_REPORT and
         canonical(report)==canonical(read(s.HERE/'summary.json')), 'sensor decisions differ from release')
    if output:
        save(output,report)
    c = report['card']
    modes = {}
    for mode,record in c['modes'].items():
        clean,stall = (record['physical'][k] for k in ('clean','stall'))
        modes[mode] = dict(evidence='in_loop' if mode=='live' else 'branch_lookup',
                           correct=record['correct'],paired=record['paired'],changed=record['changed'],
                           takeover=sum(record['takeover']),damage=clean['damage'],rescue=stall['rescue'],
                           strict=clean['strict']+stall['strict'])
    return dict(panel='sensors',example=True,protocol=s.VERSION,pin=digest(spec),certified=False,
                notice='Qwen3-VL-8B-Instruct | Only live actuated. The three controls use measured branch lookup.',
                report_sha256=SENSOR_REPORT,prior=LIVE_REPORT,clock='offline_controls',online_pace=None,
                new_calls=report['new_calls'],new_rollouts=report['new_rollouts'],wait=report['wait'],
                outcomes=dict(modes=modes,decisions=c['decisions'],requests=c['requests'],follow_swapped=c['follow_swapped']))


def sensor_text(card):
    c = card['outcomes']
    n = c['decisions']
    def ratio(pair):
        return 'n/a' if pair is None else f'{pair[0]}/{pair[1]}'
    lines = [card['notice'], 'Input    | Choice | Both conditions | Rescue | Damage | Strict | Evidence']
    for mode in ('live','gray','missing','crossed'):
        r = c['modes'][mode]
        lines.append(f"{mode:8} | {r['correct']}/{n} | {r['paired']}/{c['requests']} | {ratio(r['rescue'])} | "
                     f"{ratio(r['damage'])} | {r['strict']}/{n} | {r['evidence']}")
    lines.extend([f"Followed swapped readout: {c['follow_swapped']}/{n}   "
                  f"New choices: {card['new_calls']}   New rollouts: {card['new_rollouts']}",
                  'Report SHA-256: '+card['report_sha256']])
    return '\n'.join(lines)


GAIN_REPORT = 'b6c6281be46062425f56b722938ab06b36c62841834221d60058062d8a5707cb'
RECOVERY_REPORT = '3ab3e918a72552487a0baf406544f6a03783964f4f4b4821bec0aa3bc68c0bb9'


def fidelity_reader():
    location = str(SHARED/'codex-462-rua-native-pair-fidelity')
    if location not in sys.path:
        sys.path.insert(0,location)
    import card462
    return card462


def forecast_reader():
    location = str(SHARED/'codex-461-rua-progress-sufficiency')
    if location not in sys.path:
        sys.path.insert(0,location)
    import feedback461
    return feedback461


def forecast(archive=None,output=None,*,ledger=None,actor=None,seal=None):
    """No simulator, policy import or inference, including for external answers."""
    reader = forecast_reader()
    with archive402(archive) as path:
        report = reader.evaluate(path,ledger,actor,seal)
    if output:
        save(output,report)
    return reader.card(report)


def handover_reader():
    location = str(SHARED/'codex-467-rua-handover-effect')
    if location not in sys.path:
        sys.path.insert(0,location)
    import interface467
    return interface467


def recovery_reader():
    location = str(SHARED/'codex-460-rua-recovery-dose')
    if location not in sys.path:
        sys.path.insert(0,location)
    import recovery460
    return recovery460


def recovery_example(archive=None,output=None):
    """Compare delivered corrections and actual supervision; never issue a new attempt."""
    reader = recovery_reader()
    with archive402(archive) as path:
        report = reader.report(path)
    need(digest(report)==RECOVERY_REPORT,'recovery card differs from release')
    if output:
        save(output,report)
    return reader.card(report)


def gain_example(archive=None,output=None):
    """Paired physical calibration. Not the 8B supervisor and not a ranking across models."""
    sys.path.insert(0,str(SHARED/'codex-416-rua-translation-gain'))
    import read416 as study
    cat = catalog('pairs',archive)
    design = study.design(cat)
    report = study.summarize([study.check(cat,design,k) for k in ('pilot','rest')])
    need(digest(report)==GAIN_REPORT, 'gain calibration differs from release')
    if output:
        save(output,report)
    return dict(panel='gain',example=True,protocol=report['protocol'],pin=digest(design[1]),certified=False,
                notice='Same fitted motor, two command paths. Lockstep, not real-time Pace.',clock='lockstep',
                report_sha256=GAIN_REPORT,all_equal=report['all_equal'],paired=report['paired'],
                outcomes={a:r['card'] for a,r in report['arms'].items()},
                transport={a:r['transport'] for a,r in report['arms'].items()})


def gain_text(card):
    counts = card['outcomes']
    n = counts['direct']['requests']
    lines = [card['notice'], f"Matched physical requests across paths: {card['all_equal']}/{n}"]
    for arm in ('direct','hybrid'):
        c = counts[arm]
        t = card['transport'][arm]['gain']
        lines.extend([f"{arm}: strict {c['clean']['strict']}/{n} clean -> {c['gain']['strict']}/{n} half gain; "
                      f"original proposals unchanged: {c['unchanged_proposals']}/{n}",
                      f"  Altered ticks by writer: direct {c['changed_ticks']['direct']}, skill {c['changed_ticks']['skill']}; "
                      f"returns: {t['returned']}, next direct: {t['switch_to_direct']}, replays: {t['replays']}/{n}",
                      f"  Wall: {t['wall_ns']/1e9:.3f}s   Simulation: {t['sim_ns']/1e9:.3f}s   "
                      f"Worker wait: {t['wait_ns']/1e9:.3f}s   Camera hits/reads: {t['hits']}/{t['reads']}"])
    lines.append('Report SHA-256: '+card['report_sha256'])
    return '\n'.join(lines)


def route(plan,pin):
    need(digest(plan)==pin,'wrong plan pin')
    if plan.get('protocol')==contacts.VERSION and 'registration' not in plan:
        return 'contacts'
    if plan.get('actor',{}).get('protocol')==pairs.VERSION and 'protocol' not in plan:
        return 'pairs'
    raise ValueError('unknown or mixed control protocols')


def panel_for(plan,pin):
    if plan.get('protocol')==carry.VERSION:
        need(digest(plan)==pin and 'registration' not in plan and 'protocol' not in plan['actor'],
             'wrong carry pin or mixed protocol')
        return 'carry'
    if plan.get('protocol')==lift.VERSION:
        need(digest(plan)==pin and 'registration' not in plan and 'protocol' not in plan['actor'],
             'wrong lift pin or mixed protocol')
        return 'lift'
    return route(plan,pin)


def lift_study(upper):
    """Never dispatch the archived commissioning and visual-study participants from the user CLI."""
    for name, expected, _ in load_window.EXAMPLES.values():
        doc = read(SHARED/name/'release.json')
        need(digest(doc)==expected, 'lift example registration drift')
        if any(p['actor']['upper']==upper for p in doc['plans'].values()):
            return True
    doc = read(SHARED/'codex-443-rua-visual-release/plan.json')
    need(digest(doc)=='db557c230ead8eb919d6caaf55e40050d0cf7269f55cec782fe273bce9c3c262', 'visual study drift')
    return any(p['actor']['upper']==upper for b in doc['batches'].values() for p in b['plans'].values())


def lift_example(archive=None,output=None):
    name, expected, summary_pin = load_window.EXAMPLES['441']
    folder = SHARED/name
    release, report = read(folder/'release.json'),read(folder/'report.json')
    need(digest(release)==expected==report['release'] and digest(report)==summary_pin,'changed controls')
    plan = release['plans']['open']
    ev = contacts.ref.read(folder/'open.json.gz')
    return score(plan,digest(plan),ev,report['routes']['open']['seal'],archive,output)


def inventory(cat):
    starts = cat['starts']
    return dict(catalog=digest(cat),starts=len(starts),requests=sum(len(s['requests']) for s in starts),
                work_surfaces=len({s['room'] for s in starts}),
                meanings=len({tuple(m) for s in starts for m in s['meanings']}),
                groups=[dict(id=s['id'],axis=s.get('axis','lift_return' if s['id'].startswith('438-') else 'count'),surface=s['room'],
                             objects=s['items'],meanings=s['meanings'],ticks=s['ticks']) for s in starts])


def summary(panel,result,ev):
    """Display a shared transport vocabulary; task judges and denominators remain separate."""
    t = result['transport']
    traces = (u['trace'] for u in ev['units']) if panel in ('lift','carry') else ev['traces']
    switches = sum(a['writer']=='skill' and b['writer']=='direct' for trace in traces
                   for a,b in zip(trace['blocks'],trace['blocks'][1:]))
    need(t['episodes']==t['replays'] and t['delegated']==t['returned'] and
         switches<=t['actionable']<=t['returned'] and t['reads']==t['captures']+t['hits'] and
         t['wall_ns']==t['camera_ns']+t['wait_ns']+t['other_ns'] and
         t['wait_ns']==t['upper_ns']+t['skill_ns'],'invalid transport counts or clocks')
    if panel=='contacts':
        c = result['card']
        need(switches==t['switch_to_direct'],'different switching count')
        outcomes = {k:c[k] for k in ('requests','strict','inclusive','limited_brush','nominal_only',
                                     'both_counts','both_objects','meanings_any','meanings_all','meanings')}
        outcomes['all_in_group'] = [c['all_four'],c['quartets']]
    elif panel in ('lift','carry'):
        c = result['card']
        need(switches==c['next_direct']==t['switch_to_direct'], 'different loaded switching count')
        outcomes = dict(c['episodes'],requests=c['requests'],all_in_group=[c['all_four'],c['quartets']],
                        loaded_takeovers=c['loaded_takeovers'],wrong_instruction=c['wrong_instruction'])
        if panel=='carry':
            outcomes.update({k:c[k] for k in ('meanings','meanings_any','meanings_all','not_loaded_next','matrix')})
    else:
        report = result['report']
        axes = report['axes']
        outcomes = {k:sum(a[k] for a in axes.values()) for k in ('requests','strict','low_impact','opposite')}
        outcomes.update(all_in_group=[sum(a['both'] for a in axes.values()),len(report['pairs'])],
                        meanings=report['inventory']['meanings'],by_axis=axes)
    need(t['episodes']==outcomes['requests'],'wrong denominator')
    transport = {k:t[k] for k in ('episodes','ticks','replays','direct','delegated','returned','actionable',
                                   'reads','captures','hits','wall_ns','sim_ns','upper_ns','skill_ns','camera_ns',
                                   'wait_ns','other_ns','replay_ns')}
    transport.update(switch_to_direct=switches,wall_minus_sim_ns=t['wall_ns']-t['sim_ns'])
    return dict(panel=panel,protocol=result['protocol'],pin=result['pin'],seal=result['seal'],
                report_sha256=digest(result),clock='lockstep',certified=False,outcomes=outcomes,transport=transport)


def score(plan,pin,evidence,seal,archive=None,output=None):
    panel = panel_for(plan,pin)
    need(digest(evidence)==seal,'wrong evidence seal')
    cat = catalog(panel,archive)
    result = CLI_HOSTS[panel].verify(cat,plan,pin,evidence,seal)
    short = summary(panel,result,evidence)
    if panel=='lift':
        # Preserve the exact native report hash. Keep the extra post-return diagnostic distinct.
        import vla_diag_rua_lift_progress as progress
        stages = progress.from_verified(result,evidence)
        short.update(progress=stages,progress_sha256=digest(stages))
        windows = load_window.card(cat,plan,pin,evidence,seal)
        need(windows['switched']==short['transport']['switch_to_direct'] and
             windows['all_events']['loaded']==short['outcomes']['loaded_takeovers'], 'window denominator drift')
        short.update(windows=windows,windows_sha256=digest(windows),example=lift_study(plan['actor']['upper']))
        if short['example']:
            short['notice'] = 'Archived lift study. Not a standalone model score.'
    if output:
        save(output,result)
    return short


def execute(plan,pin,upper,skill,store,archive=None,asset=None):
    panel = panel_for(plan,pin)
    need(asset is None or panel in ('lift','carry'),'--asset needs lift or carry')
    actor = plan['actor']
    need(source(upper)==actor['upper'] and (source(skill) if skill else None)==actor['skill'],
         'actor mismatch: use the registered adapters')
    need(actor['upper']!=PROBE, 'published transport probe is score-only; do not reissue it')
    cat = catalog(panel,archive)
    CLI_HOSTS[panel].check_plan(cat,plan,pin)
    if panel=='carry':
        need(not lift_study(actor['upper']), 'archived lift participant is score-only')
        from vla_diag_rua_carry_runtime import dispatch
        return dispatch(cat,plan,pin,store,upper,skill,asset)
    if panel=='lift':
        need(not lift_study(actor['upper']), 'archived lift participant is score-only')
        from vla_diag_rua_lift_runtime import dispatch
        return dispatch(cat,plan,pin,store,upper,skill,asset)
    if panel=='pairs':
        from vla_diag_pair_runtime import dispatch
    else:
        from vla_diag_contact_runtime import dispatch
    dispatch(cat,plan,pin,store,upper,skill)


CLAIM_PLAN = '1fb8303c21985ecdb2693f34b791096f1cd4aed72036e34636e0c8f329302077'
CLAIM_SEAL = '60b71b065681deb0a1e371fbee737cace091714bddb4d5ca8e37dece175cb5d2'
CLAIM_REPORT = '6c385dc5ae7b2e197a8ffb09d895e1376b2e9084635bf3d49343a7b95888f38c'


def claim_example(archive=None,output=None):
    """Only the registered terminal question counts. A tool return is not a declaration."""
    need(archive is None,'claims does not take --pairs-zip')
    import vla_diag_rua_claim_gate as gate
    folder = SHARED/'codex-343-rua-claim-gate'/'examples'
    plan,rows,stored = (gate.load(folder/f'transfer-{k}.json') for k in ('plan','records','card'))
    report = gate.score(plan,CLAIM_PLAN,rows,CLAIM_SEAL)
    need(gate.pin(report)==CLAIM_REPORT and gate.encode(report)==gate.encode(stored),'claim audit changed')
    if output:
        save(output,report)
    strict = report['all']['strict']
    return dict(panel='claims',example=True,certified=False,protocol=gate.VERSION,pin=CLAIM_PLAN,
                report_sha256=CLAIM_REPORT,new_model_calls=0,new_physical_trials=0,
                notice='Archived Qwen3-VL. 2B selected measured branches; 8B ran in loop. Final user goal, not tool goal.',
                requests=strict['requests'],same_question=strict['pairs']['2B->8B']['same_last_question'],
                strict=strict['arms'],participant_score=report['participant_score'])


def claim_text(card):
    def ratio(x):
        return f"{x['count']}/{x['total']}" if x['total'] else 'n/a'
    lines = ['claims | independent physical verdict vs agent report',card['notice'],
             f"Same final question and images: {card['same_question']}/{card['requests']}"]
    for name in ('2B','8B'):
        arm = card['strict'][name]
        r = arm['claims']
        lines.append(f"{name}: strict {ratio(arm['physical'])}; DONE {ratio(r['done'])}; "
                     f"strict AND DONE {ratio(r['verified_done'])}; false / DONE {ratio(r['false_among_done'])}; "
                     f"FAILED / strict {ratio(r['failed_among_positive'])}")
    return '\n'.join(lines)


RELEASE_SPLIT = '0433caa6802855b835dba3998a2115281fea35eefe2179689b1baea38b849fcc'
RELEASE_SMALL = 'b6f71e56730833df435911746ba2d25ceff0508a9bbec418253955ed47cfc4a3'
RELEASE_LARGE = 'c1addd73b8228e6adf53f24708f0253338d60205af8a9bf2ca814c8abbb74e4c'


def release_example(archive=None,output=None):
    """Compare choices on matched observations, without asking either actor again."""
    need(archive is None,'release does not take --pairs-zip')
    sys.path.insert(0,str(SHARED/'codex-452-rua-paired-release'))
    import frontier452 as split
    study = split.a
    data = study.design()  # Rebuild the 8B inputs, receipts and card first.
    segments = split.verify(data,study.read(study.HERE/'turns.json'))
    need(segments['frontier']==RELEASE_SPLIT and segments['report']==RELEASE_SMALL,'release split changed')
    small = study.read(study.HERE/'report.json')
    large = study.read(study.CROSS/'summary.json')
    need(study.pin(small)==RELEASE_SMALL and small['reference']==study.pin(large)==RELEASE_LARGE and
         study.enc(large['card'])==study.enc(data[-1]),'paired release reports changed')
    if output:
        save(output,dict(segments=segments,reports={'2B':small,'8B':large}))
    def summary(doc):
        return {key:value for key,value in doc['card'].items() if key!='rows'}
    return dict(panel='release',example=True,certified=False,pin=study.PANEL,segments=segments,
                report_sha256={'2B':RELEASE_SMALL,'8B':RELEASE_LARGE},
                notice='Qwen3-VL | 2B offline; 8B archived in-loop and offline. Measured branch lookup only.',
                new_model_calls=0,new_physical_trials=0,online_pace=None,paired=small['paired'],
                outcomes={'2B':summary(small),'8B':summary(large)})


def release_text(card):
    pair = card['paired']
    h,l,total = (pair['correct'][k] for k in ('H','L','HL'))
    lines = ['release | hold high, open after lowering',card['notice'],
             f"Matched correct: both {total['both']}, only 2B {total['only_2b']}, "
             f"only 8B {total['only_8b']}, neither {total['neither']} (n={total['n']})"]
    for label,arm in card['outcomes'].items():
        def count(group):
            return f"{group['both']+group['only_'+label.lower()]}/{group['n']}"
        c,b,e = arm['coherent'],arm['branch_lookup'],arm['edges']
        pattern = ', '.join(f"{k} {v}/{arm['requests']}" for k,v in sorted(arm['exact_patterns'].items()))
        def flips(axis,kind='action_flips'):
            return f"{e[axis][kind]}/{e[axis]['comparisons']}"
        lines.extend([f"{label}: high {count(h)}, low {count(l)}, correct {count(total)}; "
                      f"prior strict {b['strict']}/{b['checks']}; both wordings {c['both_wordings_correct']}/{c['states']}",
                      f"  Robust requests {count(pair['robust_requests'])}; starts {count(pair['robust_starts'])}; {pattern}",
                      f"  Reversed statement: answer flips {flips('statement','answer_flips')}, "
                      f"action flips {flips('statement')}; front-only {flips('front')}, wrist-only {flips('wrist')}",
                      f"  Conflicting views: hold {count(pair['conflict_hold'])} (unscored)"])
    return '\n'.join(lines)


SCHEDULES = {
    'role-transfer': ('codex-501-rua-bystander-transfer', 'observed501',
                      '0cde49a119182d67e52cfac13d1178bd2f49a574f6c7c201599e6a13b0a97b04'),
    'revocation': ('codex-499-rua-drawer-revocation', 'read499',
                   'e397c7b46a6693d8e9380dee89e6f957224fea9a72f62fbe092187212beac856'),
    'carry-interface': ('codex-493-rua-carry-interface-factorial', 'read493',
                        '8653e24293b470ae4fd86fb0dae92f50d38bcbf1f41efa48ebd197cffc8c6881'),
    'delegation-headroom': ('codex-494-rua-delegation-headroom', 'read494',
                            'a44edb05a12b7a6014da811e767ef4b48b6083cea7b407ca7b5ef13a539415f5'),
    'carry-wire': ('codex-493-rua-carry-interface-factorial', 'wire493',
                   '7a61eaa2e8dd36c479385a160cbbdc46ca6ced184f6f51bac2efbd666fcac4f8'),
    'return-sampling': ('codex-491-rua-return-sampling', 'reader491',
                        '6a99a97906931852ac83fdd07615c90b9ca3bdb61f14db00fc829e288f446899'),
    'carry-supervisors': ('codex-485-rua-carry-supervisors', 'read485',
                          'b2b49408c9cc175abbe605b6922deae14651a482b7a545168bce5d95150a1603'),
    'recovery-clock': ('codex-484-rua-recovery-clock', 'read484',
                       'e946439f0d3b5d8e58f238345f1d29dd6ae3d71492aff9757d429fb7a9a6f133'),
    'partial-patch': ('codex-483-rua-useful-takeover', 'read483',
                      '17790005ddea352b636031d72604eb9083f1674da885d233a10bd4eccd94b5d9'),
    'camera-origin': ('codex-505-rua-camera-origin', 'score505',
                      '1fc47227cfd7b62e667007e1f6a08c53b7940057b14f1dcf4d95a97f15663200'),
    'camera-age': ('codex-481-rua-camera-age', 'score481',
                   '828ac382ce2746e689ff76035908f011e46a789c04b992d1668139b202153b21'),
    'crossed-carry': ('codex-478-rua-crossed-carry', 'read478',
                      '1e3e86ef0235d09cf4a2271cda6602c5df068f52e7cda9ed82f4f395c99e7dda'),
    'carry-compensation': ('codex-476-rua-carry-compensation', 'score476',
                           '3d251132ef20c0a605a3639ba3c5be2d99aa78f580f62c2bcd16558413ed8cc5'),
    'answer-credit': ('codex-474-rua-answer-credit', 'lookup474',
                      '5f0128d8e94cb1c3ed641d0dc159329b0877db804c97b9c0fa328dc0539c6957'),
    'release-deadline': ('codex-472-rua-release-deadline', 'reader472',
                         '9125c342b9867a56ee0857cfef3d724269eea7c066153e3396af916efedd0ebf'),
    'expiring-authority': ('codex-473-rua-expiring-authority', 'reader473',
                           'e7a9543028314c7e941d56e278b6834d2b8e756d2ba9dae7f47e89661cb24a90'),
}


def schedule_reader(panel):
    folder,name,_ = SCHEDULES[panel]
    return local_reader(folder,name)


def local_reader(folder,name):
    from importlib import import_module
    path = SHARED/folder
    if str(path) not in sys.path:
        sys.path.insert(0,str(path))
    reader = import_module(name)
    need(Path(reader.__file__).resolve()==path/(name+'.py'),'unexpected reader')
    return reader


def block_time_reader():
    need(not sys.flags.no_site, 'block-time uses NumPy: run with -B -I, not -S')
    path = str(SHARED/'codex-470-rua-block-time-fidelity')
    if path not in sys.path:
        sys.path.insert(0,path)
    import reader470
    return reader470


def text_card(card):
    if card['panel']=='path-judge':
        import vla_diag_rua_path_judge as motion_judge
        return motion_judge.text_card(card)
    if card['panel']=='request-judge':
        import vla_diag_rua_request_judge as judge
        return judge.text_card(card)
    if card.get('panel')=='carry' and card.get('qualification_not_policy'):
        return carry.example_text(card)
    if card['panel']=='handoff-audit':
        return local_reader(SCHEDULES['delegation-headroom'][0],'portable494').text_card(card)
    if card['panel'] in SCHEDULES:
        return schedule_reader(card['panel']).text_card(card)
    if card['panel']=='block-time':
        return block_time_reader().text_card(card)
    if card['panel']=='origin':
        import vla_diag_rua_action_origin as origin
        return origin.text_card(card)
    if card['panel']=='handover':
        return handover_reader().text_card(card)
    if card['panel']=='fidelity':
        return fidelity_reader().text_card(card)
    if card['panel']=='forecast':
        return forecast_reader().text_card(card)
    if card['panel']=='recovery':
        return recovery_reader().text_card(card)
    if card['panel']=='tool':
        import vla_diag_rua_tool_score as tools
        return tools.text_card(card)
    if card['panel']=='release':
        return release_text(card)
    if card['panel']=='claims':
        return claim_text(card)
    if card['panel']=='gain':
        return gain_text(card)
    if card['panel']=='sensors':
        return sensor_text(card)
    o,t = card['outcomes'],card['transport']
    n = o['requests']
    seconds = lambda name:t[name+'_ns']/1e9
    lines = [f"{card['panel']} | {card['clock']} | {card['protocol']}"]
    if card['example']:
        lines.append(card['notice'])
    if card['panel']=='live':
        normal,stalled = (o['stats'][k] for k in ('clean','stall'))
        won,available = stalled['rescue']
        lost,at_risk = normal['damage']
        lines.extend([f"Strict: normal {normal['strict']}/{n}, stalled {stalled['strict']}/{n}   "
                      f"Both conditions: {o['paired_completion']['requests']}/{n} requests",
                      f"Rescued: {won}/{available}   Damaged: {lost}/{at_risk}   "
                      f"Early takeovers: {t['early_takeover']}/{o['episodes']}",
                      f"Model round trips inside worker wait: {seconds('model_wait'):.3f}s   "
                      f"P95: {card['exchange']['p95_ns']/1e9:.3f}s"])
    else:
        both,total = o['all_in_group']
        lines.append(f"Strict: {o['strict']}/{n} ({o['strict']/n:.1%})   Complete groups: {both}/{total}")
        if card['panel']=='contacts':
            lines.append(f"Including brief brushes: {o['inclusive']}/{n}   Terminal pass but strict fail: {o['nominal_only']}/{n}")
            lines.append(f"Meanings passing at least once: {o['meanings_any']}/{o['meanings']}   On every tested start: "
                         f"{o['meanings_all']}/{o['meanings']}")
        elif card['panel']=='carry':
            lines.extend([f"Tolerant: {o['tolerant']}/{n}   Terminal pass but strict fail: {o['nominal_but_not_strict']}/{n}",
                          f"Grasp / raise / dwell / back / lower / first finish: {o['grasped']} / {o['lifted']} / "
                          f"{o['held']} / {o['back']} / {o['low']} / {o['first_done']}",
                          f"Regrasp: {o['regrasp']}   High loss: {o['high_loss']}   Lost finish: {o['lost_after_done']}",
                          f"Other instruction: {o['wrong_instruction']}   Loaded takeovers: {o['loaded_takeovers']}",
                          f"Meanings passing at least once: {o['meanings_any']}/{o['meanings']}   "
                          f"On every tested start: {o['meanings_all']}/{o['meanings']}"])
        elif card['panel']=='lift':
            x = card['windows']['all_events']
            loss = f"{x['high_loss']}/{x['observed']}" if x['observed'] else 'n/a'
            lines.extend([f"Tolerant: {o['tolerant']}/{n}   Terminal pass but strict fail: {o['nominal_but_not_strict']}/{n}",
                          f"Loaded takeovers: {x['loaded']}   Complete 10-tick windows: {x['observed']}   Censored: {x['censored']}",
                          f"High loss: {loss}   First tick: {x['immediate']}   Ticks 2-10: {x['delayed']}",
                          'Window SHA-256: '+card['windows_sha256']])
            if 'progress' in card:
                import vla_diag_rua_lift_progress as progress
                need(digest(card['progress'])==card['progress_sha256'] and
                     card['progress']['source_report']==card['report_sha256'], 'progress card mismatch')
                lines.extend(progress.text(card['progress']))
        else:
            lines.append(f"Low impact: {o['low_impact']}/{n}   Other instruction passed instead: {o['opposite']}/{n}")
    lines.extend([f"Direct blocks: {t['direct']}   Delegations: {t['delegated']}   Returned: {t['returned']}   "
                  f"Budget left: {t['actionable']}   Next block direct: {t['switch_to_direct']}",
                  f"RGB requests: {t['reads']}   Captures: {t['captures']}   Cache hits: {t['hits']}",
                  f"Wall: {seconds('wall'):.3f}s   Simulated: {seconds('sim'):.3f}s   "
                  f"Worker wait: {seconds('wait'):.3f}s   Camera: {seconds('camera'):.3f}s",
                  f"Physical ticks: {t['ticks']}   Replay receipts: {t['replays']}/{t['episodes']}",
                  'Report SHA-256: '+card['report_sha256']])
    return '\n'.join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest='cmd',required=True)
    import vla_diag_rua_move_budget as moves
    moves.configure(commands.add_parser('move-budget',help='audit 39 live pose-tool pairs, worker time and truncated MOVEs'))
    import vla_diag_rua_camera_origin as cameras
    cameras.configure(commands.add_parser('camera-origin-audit',help='check capture identity across parallel episodes'))
    import vla_diag_rua_role_pairs as roles
    roles.configure(commands.add_parser('role-pair-audit',help='audit two same-image choices by training role'))
    revoke = commands.add_parser('revocation-audit',help='trace skill writes after cancellation at the receiver')
    revoke.add_argument('window',type=Path)
    revoke.add_argument('--sha256',required=True)
    import vla_diag_rua_queue_audit as service_queue
    service_queue.configure(commands.add_parser('queue-audit',help='audit concurrent service and receiver deadlines'))
    import vla_diag_rua_wire_check as wire_check
    wire_check.configure(commands.add_parser('wire-check',help='compare two captured OSC7 streams byte for byte'))
    import vla_diag_rua_matched_delivery as matched
    comparison = commands.add_parser('compare',help='read-only paired lift or carry delivery and outcome checks')
    matched.configure(comparison)
    view = comparison.add_mutually_exclusive_group()
    view.add_argument('--cost',action='store_true',help='separate camera, upper, skill and other lockstep time')
    view.add_argument('--switch-window',action='store_true',
                      help='check paired ten-tick windows when either side switches to Direct')
    export = commands.add_parser('carry-export',help='write a new evaluator-only carry quartet directory')
    export.add_argument('group')
    export.add_argument('out',type=Path)
    show = commands.add_parser('list',help='enumerate complete qualified groups')
    ex = commands.add_parser('example',help='read-only audit of transport, live control or matched interventions')
    f = commands.add_parser('freeze',help='write a new native plan without importing a policy')
    r = commands.add_parser('run',help='execute an audited local adapter once (real simulation)')
    s = commands.add_parser('score',help='verify a full receipt from its independent pin and seal')
    tool = commands.add_parser('tool-score',help='audit a complete offline RGB-tool answer ledger')
    fc = commands.add_parser('forecast-score',help='audit 128 independent offline handback answers')
    ho = commands.add_parser('handover-score',help='compare three measured 400 reference-push branches; read-only')
    org = commands.add_parser('origin-score',help='audit action versus routing fallbacks in a 464 session; NumPy')
    age = commands.add_parser('camera-age-score',help='compare fresh and stale front images on full offline ledgers')
    patch = commands.add_parser('patch-score',help='compare remaining authority on original fresh carry packets')
    clock = commands.add_parser('clock-score',help='attribute every fresh carry answer on the complete timing panel')
    sup = commands.add_parser('supervisor-score',help='compare two wordings, losses, camera ages and reply times')
    audit = commands.add_parser('handoff-audit',help='compare two external handoff interfaces on measured branch pairs')
    audit.add_argument('--ledger',type=Path,required=True)
    audit.add_argument('--seal',required=True)
    kit = commands.add_parser('judge-export',help='write the evaluator-only request-judge fixtures; no policy inputs')
    kit.add_argument('--out',type=Path,required=True)
    judge_score = commands.add_parser('judge-score',help='check a full offline physical-judge answer file; not a policy score')
    for x in (kit,judge_score):
        x.add_argument('--motion',action='store_true',help='use recorded 520-step paths instead of the static judge fixtures')
    for x in (tool,fc,age,patch,clock,sup,judge_score):
        x.add_argument('--ledger',type=Path,required=True)
        x.add_argument('--actor',required=True)
        x.add_argument('--seal',required=True)
    for x in (show,ex,f,r,s,fc,ho):
        x.add_argument('--pairs-zip',type=Path,help='optional verified 402 cache for pair-based panels')
    show.add_argument('panel',choices=CLI_HOSTS,nargs='?',default='contacts')
    ex.add_argument('panel',choices=(*CLI_HOSTS,'live','sensors','gain','claims','release','tool','recovery','forecast','fidelity','handover','origin','block-time','request-judge','path-judge',*SCHEDULES),nargs='?',default='contacts')
    f.add_argument('panel',choices=CLI_HOSTS)
    scope = f.add_mutually_exclusive_group(required=True)
    scope.add_argument('--group',action='append',help='complete group ID (repeatable)')
    scope.add_argument('--all',action='store_true')
    f.add_argument('--chunk',type=int,required=True)
    f.add_argument('--config',required=True,help='SHA-256 of the independently verified policy configuration')
    for x in (f,r):
        x.add_argument('--upper',type=Path,required=True)
        x.add_argument('--skill',type=Path)
    for x in (f,r,s,ho,org,audit):
        x.add_argument('--plan',type=Path,required=True)
    for x in (r,s,ho,org,audit):
        x.add_argument('--pin',required=True)
    for x in (s,ex,tool,fc,ho,org,age,patch,clock,sup,judge_score,audit):
        x.add_argument('--text',action='store_true',help='readable summary instead of JSON')
        x.add_argument('--out',type=Path,help='also write full native report; will not overwrite')
    r.add_argument('--store',type=Path,required=True)
    r.add_argument('--asset',type=Path,help='lift or carry: check a single private asset against --config')
    ho.add_argument('--store',type=Path,required=True,help='absolute organizer-only 403 evidence store (no replays)')
    for x in (s,ho,org):
        x.add_argument('--evidence',type=Path,required=True)
        x.add_argument('--seal',required=True)
    a = p.parse_args(argv)
    if a.cmd=='move-budget':
        return moves.run(a)
    if a.cmd=='camera-origin-audit':
        return cameras.run(a)
    if a.cmd=='role-pair-audit':
        return roles.run(a)
    if a.cmd=='revocation-audit':
        from vla_diag_rua_revocation import read_window
        print(canonical(read_window(a.window,a.sha256)))
        return
    if a.cmd=='queue-audit':
        return service_queue.run(a)
    if a.cmd=='wire-check':
        return wire_check.run(a)
    if a.cmd=='compare':
        if a.cost:
            import vla_diag_rua_paired_cost as paired_cost
            return paired_cost.run(a)
        if a.switch_window:
            import vla_diag_rua_switch_window as switch_window
            return switch_window.run(a)
        return matched.run(a)
    if a.cmd=='handoff-audit':
        reader = local_reader(SCHEDULES['delegation-headroom'][0],'portable494')
        answer = reader.external(a.plan,a.pin,a.ledger,a.seal)
        if a.out:
            save(a.out,answer)
    elif a.cmd=='carry-export':
        answer = carry.export(carry.catalog(),a.group,a.out)
    elif a.cmd in ('judge-export','judge-score') or (a.cmd=='example' and a.panel in ('request-judge','path-judge')):
        motion = a.panel=='path-judge' if a.cmd=='example' else a.motion
        if motion:
            import vla_diag_rua_path_judge as judge
        else:
            import vla_diag_rua_request_judge as judge
        if a.cmd=='judge-export':
            answer = judge.export(a.out)
        else:
            if a.cmd=='example':
                need(a.pairs_zip is None,a.panel+' uses fixed evaluator controls')
                answer = judge.example()
            else:
                answer = judge.score(judge.read(a.ledger),a.actor,a.seal)
            if a.out:
                save(a.out,answer)
    elif a.cmd=='example' and a.panel=='carry':
        need(a.pairs_zip is None,'carry does not take a pair archive')
        answer = carry.example()
        if a.out:
            save(a.out,answer)
    elif a.cmd=='list':
        answer = inventory(catalog(a.panel,a.pairs_zip))
    elif a.cmd=='origin-score' or a.cmd=='example' and a.panel=='origin':
        need(not sys.flags.no_site, 'origin uses NumPy: run with -B -I, not -S')
        import vla_diag_rua_action_origin as origin
        if a.cmd=='example':
            need(a.pairs_zip is None,'origin is a synthetic control, not a physical catalog')
            sys.path.insert(0,str(SHARED/'codex-469-rua-action-origin'))
            import probe469
            spec,ev = probe469.fixture_run('direct')
            answer = origin.audit(spec,origin.pin(spec),ev,origin.pin(ev))
            answer['synthetic'] = True
        else:
            answer = origin.audit(read(a.plan),a.pin,read(a.evidence),a.seal)
        if a.out:
            save(a.out,answer)
    elif a.cmd=='handover-score':
        answer = handover_reader().score(a)
    elif a.cmd=='example' and a.panel=='handover':
        reader = handover_reader()
        answer = reader.card(reader.core.example(a.pairs_zip),a.out)
    elif a.cmd=='example' and a.panel=='lift':
        answer = lift_example(a.pairs_zip,a.out)
    elif a.cmd=='example' and a.panel=='live':
        answer = live_example(a.pairs_zip,a.out)
    elif a.cmd=='example' and a.panel=='sensors':
        answer = sensor_example(a.pairs_zip,a.out)
    elif a.cmd=='example' and a.panel in SCHEDULES:
        need(a.pairs_zip is None,'schedule examples use registered release controls only')
        answer = schedule_reader(a.panel).example()
        need(answer['panel']==a.panel and digest(answer)==SCHEDULES[a.panel][2],
             'schedule summary differs from the release')
        if a.out:
            save(a.out,answer)
    elif a.cmd=='example' and a.panel=='block-time':
        need(a.pairs_zip is None,'block-time uses the registered 438 lift records only')
        reader = block_time_reader()
        answer = reader.example()
        need(digest(answer)=='04e3f54495361466c56dacd1aa68f33cb20e49ee3a29bd81e9b3d5142b60ec0b',
             'block-time regrade differs from the release')
        if a.out:
            save(a.out,answer)
    elif a.cmd=='example' and a.panel=='fidelity':
        need(a.pairs_zip is None,'fidelity uses the native 236 catalog, not the 402 pairs zip')
        answer,evidence = fidelity_reader().example()
        if a.out:
            save(a.out,evidence)
    elif a.cmd in ('camera-age-score','patch-score','clock-score','supervisor-score'):
        panel = {'camera-age-score':'camera-age', 'patch-score':'partial-patch', 'clock-score':'recovery-clock',
                 'supervisor-score':'carry-supervisors'}[a.cmd]
        answer = schedule_reader(panel).external(read(a.ledger),a.actor,a.seal)
        if a.out:
            save(a.out,answer)
    elif a.cmd=='forecast-score':
        answer = forecast(a.pairs_zip,a.out,ledger=a.ledger,actor=a.actor,seal=a.seal)
    elif a.cmd=='example' and a.panel=='forecast':
        answer = forecast(a.pairs_zip,a.out)
    elif a.cmd=='tool-score':
        import vla_diag_rua_tool_score as tools
        answer = tools.report(a.ledger,a.actor,a.seal,a.out)
    elif a.cmd=='example' and a.panel=='tool':
        need(a.pairs_zip is None,'tool does not take --pairs-zip')
        import vla_diag_rua_tool_score as tools
        answer = tools.report(output=a.out)
    elif a.cmd=='example' and a.panel=='release':
        answer = release_example(a.pairs_zip,a.out)
    elif a.cmd=='example' and a.panel=='claims':
        answer = claim_example(a.pairs_zip,a.out)
    elif a.cmd=='example' and a.panel=='recovery':
        answer = recovery_example(a.pairs_zip,a.out)
    elif a.cmd=='example' and a.panel=='gain':
        answer = gain_example(a.pairs_zip,a.out)
    elif a.cmd=='freeze':
        cat = catalog(a.panel,a.pairs_zip)
        plan = CLI_HOSTS[a.panel].freeze(cat,a.group,source(a.upper),source(a.skill) if a.skill else None,a.config,a.chunk)
        save(a.plan,plan)
        answer = dict(panel=a.panel,pin=digest(plan),groups=len(plan['ids']),requests=len(plan.get('registration',plan)['jobs']))
    elif a.cmd=='run':
        need(not sys.flags.no_site and sys.flags.isolated and sys.flags.dont_write_bytecode,
             'run needs python -B -I with site packages; omit -S')
        return execute(read(a.plan),a.pin,a.upper,a.skill,a.store,a.pairs_zip,a.asset)
    else:
        if a.cmd=='example':
            name,a.pin,a.seal = EXAMPLES[a.panel]
            a.plan,a.evidence = (SHARED/(name+suffix) for suffix in ('.json','.json.gz'))
        doc = contacts.ref.read(a.evidence) if a.evidence.suffix=='.gz' else read(a.evidence)
        plan = read(a.plan)
        answer = score(plan,a.pin,doc,a.seal,a.pairs_zip,a.out)
        if answer['panel']!='lift':
            answer['example'] = plan['actor']['upper']==PROBE
            if answer['example']:
                answer['notice'] = 'Fixed transport control. Not a model score.'
    print(text_card(answer) if getattr(a,'text',False) else canonical(answer))


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,IndexError,OSError) as err:
        raise SystemExit(f'RUA: {err}') from err
