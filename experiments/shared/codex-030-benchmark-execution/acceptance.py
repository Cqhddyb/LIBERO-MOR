"""Verify the public Codex-030 examples offline. No new inference, simulation or official submissions."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import attempt_change_witness
import change_witness
import core_recount
import external_projection as external
import factor_statistics as factor
import motion_projection as motion
import motion_witness
import rule_controls as rules
import vla_diag_route as route
import vla_diag_route_opportunities as opportunities
from vla_diag_attempts import attempt_report
from vla_diag_attempt_changes import report as attempt_changes
from vla_diag_binding import binding_report
from vla_diag_compare import compare_panels, verified
from vla_diag_report import report
from vla_diag_stages import need

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent/'stage8b-prefix-complete'
# Only add a digest after the separate private and local checks agree. Never auto-pin from disk.
PROJECTIONS = {
    '03': ('external_core.json', '18bd9dbf4eea0400acab71f7468aa215e7835be95550e07372f37002081043af'),
    '05d': ('motion_core.json', '925c455ef57bf2ea97cb1d4acaf3a6199e8cdf6dd0a4c3277c2c8b930616c7c3'),
    '07c': ('factor_projection.json', 'e3e24b98fb38a8c8416d8e1b7b0acb1f6248757fa0f549f5547a47b55e7baa6a'),
    '09b': ('policy_changes.json', '78bdfb9f2e45a4d3af8a6a3f3acc982999baa05c543f14edd7a8b1e13c72f5ab'),
}


def read_pin(path, pin):
    need(not path.is_symlink(), 'Linked input: '+path.name)
    if pin is None:
        need(not path.exists(), 'Unregistered projection: '+path.name)
        return None
    need(path.is_file(), 'Missing published file: '+path.name)
    raw = path.read_bytes()
    need(hashlib.sha256(raw).hexdigest()==pin, 'Changed public file: '+path.name)
    data = json.loads(raw)
    need(isinstance(data,dict), 'Invalid published document: '+path.name)
    return data


def check_factor_card(path, summary):
    need(not path.is_symlink(), 'Linked calibration card')
    if summary is None:
        need(not path.exists(), 'Unregistered calibration card')
        return
    need(path.is_file(), 'Missing calibration card')
    text = path.read_text(encoding='utf8')  # Normalize checkout line endings, not Markdown content.
    need(hashlib.sha256(text.encode('utf8')).hexdigest() == summary['card_sha256'],
         'Calibration Markdown differs from independently checked projection')


def prefix_receipts():
    # Keep the Stage 8B imports independent of the other experiment adapters.
    check = subprocess.run([sys.executable,'-m','unittest','discover','-s',str(ARCHIVE),
                            '-p','test_published_receipts.py','-q'],capture_output=True,text=True,timeout=45)
    need(check.returncode==0 and 'Ran 1 test ' in check.stderr, 'Stage 8B receipt verification failed')
    clean = json.loads((ARCHIVE/'clean_only.json').read_bytes())['summary']
    replay = json.loads((ARCHIVE/'partial_replay.json').read_bytes())['arms']
    results = json.loads((ARCHIVE/'sensitivity.json').read_bytes())
    probes = [p for row in replay.values() for p in row['probes'].values()]
    return dict(clean={k:[v['success'],v['n']] for k,v in clean.items()},
                coverage={k:sum(p[k] for p in probes) for k in ('observed','frozen','withheld')},
                formal_gate=results['formal_gate'],formal_complete=results['formal_complete'])


def paired_smoke():
    prior,current = HERE/'smoke',HERE/'motion_smoke'
    before,after = verified(prior),verified(current)
    need([x[0]['card_sha256'] for x in (before,after)]==[
        '730b189845874867b740cc0b8e612b16f13dee69777b26729a5ce679ffe4de4b',
        '4d9948059c29d43df0ce7d1697436b6307a1b93e1248fdce6688494b0f66a3f0'], 'Smoke fixture drift')
    diff = compare_panels(before,after)
    outcome = diff['by_probe']['C2_rebind']['retained_given_both_strict20']
    need(diff['common']==2 and outcome['neither']==1,'Unexpected smoke retention')
    attempts = attempt_report(*after)['by_probe']
    need(attempt_report(*before)['status']=='not_observed' and
         attempts['s0']['targets']['outcomes']['later_different_attempt']==1 and
         attempts['s0']['episodes']['path_by_endpoint']['transport_no_path']['terminal']==1 and
         attempts['C2_rebind']['episodes']['path_by_endpoint']['all_targets']['lost']==1,
         'Smoke attempt boundaries changed')
    return dict(matched_starts=diff['common'],rebound_lost_after_both_strict20=outcome['neither'],
                report_sha256=route.sha(report(current,prior).encode()))


def upper_receipts():
    ledgers = [read_pin(HERE/f'route_{s}.json',p) for s,p in rules.PINS.items()]
    cards = [route.card(doc) for doc in ledgers]
    contrast = route.contrast(*cards)
    split = dict(left=cards[0],right=cards[1],right_vs_left=contrast)
    rendered = (json.dumps(split,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
    need(route.sha(rendered)=='b38b805c1db66b94cc26dfdcfe3d61a20e73ccc6d0cdacb46289f77c5ebc7b94','Routing drift')
    controls = rules.compare(
        read_pin(HERE/'rules_2b.json','9df14e3eb9261237acb49b1c7c60eb7b1aa5edc1955ed76199f87cf9487f50c0'),
        read_pin(HERE/'rules_8b.json','1b661f4f607fa4013f3d45245a0001c1422204fd181d22ef774b848788f49c38'))
    rendered = (json.dumps(controls,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
    need(route.sha(rendered)=='5195722885dbca1a892aa1efbb85275c5a0081ed43a51f37e01b6302c809edeb','Rule check drift')
    physical,language = {},{}
    for name,c,r in zip(rules.PINS,cards,controls,strict=True):
        physical[name] = dict(physical_branches=c['physical_branches'],control_calls=c['control_calls'],
            shadow_calls=c['shadow_calls'],formal_n=c['formal_n'],development_signal=c['development_signal'],
            rule_reversals=c['paired_queries']['reverse_grip_rule'],
            state_changes=c['paired_queries']['grip_truth_changed'])
        language[name] = dict(physical_runs=r['physical_runs'],control_calls=r['controls'],
            **{k:{s:r[k][s] for s in ('correct','full_quartets')} for k in ('gray','stored_rgb')})
    checks = opportunities.compare(*ledgers)
    pin = route.sha(route.canonical(checks).encode())
    need(pin=='d4fd8d91140227e99e27f7cb7fc06ffddf51fb65ea415d5eead31f383ce596b7', 'Branch opportunity drift')
    return physical,language,dict(sha256=pin,new_episodes=0,formal_n=0,
        panels={name:{section:r[section] for section in ('primary','pairs','quartets')}
                for name,r in zip(rules.PINS,checks,strict=True)})


def history_receipts():
    import history_probe
    results = history_probe.compare(
        read_pin(HERE/'history_2b.json','cc567788fc72069fb7c04ce2b248b5e977f6705298c150fb23e725ec61c5a81e'),
        read_pin(HERE/'history_8b.json','fe5f02e4d5d1f00ff7b350ef5a511a8d8c7ef9e316a7001269a99f69588ac17e'))
    rendered = (json.dumps(results,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
    need(route.sha(rendered)=='6df6cda2443486cd8c52a7bb284106ff0c532f112aa7d05aa8f6d0d878648317','Three-frame comparison drift')
    return {r['size']:r for r in results}


def supplemental(tag,doc,external_doc):
    if tag=='03':
        from vla_diag_motion import motion_report
        from vla_diag_report import render
        card,stage,rows = external.unpack(doc)
        motion.require_core(card)
        text = render(card,stage,motion_report(rows,card))
        need((HERE/'external_card.md').read_text(encoding='utf8')==text, 'External Markdown differs')
        from vla_diag_sensors import render as render_sensors, sensor_report
        from retention_projection import check as check_retention
        sensors = sensor_report(card,rows)
        need((HERE/'external_sensors.md').read_text(encoding='utf8')==render_sensors(sensors),
             'Sensor Markdown differs')
        sensor_pin = hashlib.sha256(core_recount.canonical(sensors)).hexdigest()
        need(sensor_pin=='f7e77b5186fc49ebb10ed2410df50046bfa829832ea6797a06314ff1f398e9cc',
             'Matched sensor events differ')
        binding = binding_report(card,rows)
        core_recount.check_binding(doc,binding)
        binding_pin = hashlib.sha256(core_recount.canonical(binding)).hexdigest()
        need(binding_pin=='33bc572474200ef4e9a342bc0ed3ffb136c6f48f1688d3341749382a4493e902',
             'Joint binding counts differ')
        return dict(independent_count_sha256=core_recount.check(doc,card,stage),sensors_sha256=sensor_pin,
                    binding_sha256=binding_pin,
                    retention_recount_sha256=check_retention(doc,sensors),
                    card=card['card_sha256'],episodes=stage['n'],clean=stage['by_probe']['s0']['strict'],
                    task_coverage=card['diagnostics']['tasks_at_least_1_to_5'])
    if tag=='05d':
        need(external_doc is not None,'Motion repeat requires the original')
        result = motion.repeat_report(external_doc,doc)
        pins = change_witness.verify('05d',doc,result['changes'],external_doc)
        repeated = result['repeat']
        rows = motion.unpack(doc,'repeat')[1]
        attempts_pin = motion_witness.check(doc,attempt_report(repeated['card'],rows))
        old,_,before = external.unpack(external_doc)
        binding = binding_report(repeated['card'],rows,(old,before))
        core_recount.check_binding(doc['base'],binding,external_doc)
        matched = binding['all']['paired']
        need(all(r['before_only']==r['after_only']==0 for r in matched.values()), 'Repeat quartet drift')
        return dict(independent_count_sha256=core_recount.check(doc['base'],repeated['card'],repeated['stages']),
                    matched=result['changes']['common'],comparison_sha256=pins['03-to-repeat'],
                    attempts_sha256=attempts_pin,additional_independent_trials=0,
                    status=result['repeat']['motion']['status'])
    if tag=='07c':
        import factor_card
        result, validation, arithmetic, quartets = factor_card.audit(doc)
        primary = result['effects']['swapped_requested']['contrasts']
        text = factor_card.render(result, validation)
        return dict(independent_recount=arithmetic, binding_recount=quartets,
                    card_sha256=hashlib.sha256(text.encode('utf8')).hexdigest(),
                    binding_sha256=hashlib.sha256(core_recount.canonical(validation)).hexdigest(),
                    denominators=result['n'],complete_blocks=len(result['runs']),fit_failures=result['fit_failures'],
                    conditional_responses={k:v['gate']['response'] for k,v in primary.items()},
                    causal_attribution=result['attribution'])
    need(tag=='09b','Unknown panel')
    reports = motion.changes_report(doc)
    changes = reports['changes']
    pins = change_witness.verify('09b',doc,changes)
    bundles = {}
    for arm,record in doc['policies'].items():
        core_recount.check(record['base'],reports[arm]['card'],reports[arm]['stages'])
        bundles[arm] = reports[arm]['card'],motion.unpack(record,arm)[1]
        motion_witness.check(record,attempt_report(*bundles[arm]))
    motion_pins = {}
    for left,right in motion.panel.PAIRS:
        binding = binding_report(*bundles[right],before=bundles[left])
        core_recount.check_binding(doc['policies'][right]['base'],binding,doc['policies'][left]['base'])
        motion_pins[left+'-to-'+right] = attempt_change_witness.check(
            doc['policies'][left],doc['policies'][right],attempt_changes(bundles[left],bundles[right]))
    return {k:dict(matched=v['common'],clean=v['by_probe']['s0']['strict'],comparison_sha256=pins[k],
                   motion_changes_sha256=motion_pins[k],
                   swap_gains_by_clean=v['by_probe'][change_witness.SWAP]['probe_by_clean_before_after']['01'])
            for k,v in changes.items()}


def verify():
    need(__debug__, 'Assertions required')
    physical,language,branches = upper_receipts()
    checked = {'stage8b':prefix_receipts(),'03+05c-smoke':paired_smoke(),
               '07b':factor.fit_receipts(HERE/'factor_training.json'),'08b3':physical,'08c':language,
               '08d':history_receipts(),'08e':branches}
    docs = {tag:read_pin(HERE/file,pin) for tag,(file,pin) in PROJECTIONS.items()}
    pending = []
    for tag,doc in docs.items():
        if doc is None:
            pending.append(tag)
        else:
            checked[tag] = supplemental(tag,doc,docs['03'])
    check_factor_card(HERE/'factor_card.md', checked.get('07c'))
    if docs['07c'] is not None:
        from factor_binding import changes as layout_changes
        # Post-hoc consistency check only. Do not add another panel, trial count or response gate.
        layouts = core_recount.canonical(layout_changes(docs['07c']))
        need(hashlib.sha256(layouts).hexdigest() == '8270d8022c437d7e77c3e96277c8d899bfa40b00c08e986c5260f6e501ab737e',
             'Changed development layout transitions')
    return dict(schema='codex-030-public-acceptance-v1',public_checks=checked,unpublished=pending,
                all_public_checks_present=not pending,physics_repeated=False,official=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--available',action='store_true',help='Allow whole panels not yet published, never bad receipts')
    p.add_argument('--json',action='store_true',help='Print machine-readable summaries with denominators')
    args = p.parse_args()
    result = verify()
    if args.json:
        print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
    else:
        print('Recomputed:',', '.join(result['public_checks']))
        print('Not yet published:',', '.join(result['unpublished']) or 'none')
        print('Public evidence only. No new physics, leaderboard certification or model pass decision.')
    return 0 if args.available or result['all_public_checks_present'] else 2


if __name__=='__main__':
    raise SystemExit(main())
