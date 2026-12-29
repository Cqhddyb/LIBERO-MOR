"""Freeze the entry audit, not a ranking or execution permission. Standard library only."""
from collections import Counter
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
ROOT = SHARED.parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import vla_diag_atlas_entry as entry
from vla_diag_atlas_entry import gate, native, need

# Each classification is a manual review of a specific, pinned implementation.
SOURCES = {
    'experiments/shared/vla-diag-multimodel-and-pace/policy_ipc_worker.py': '3e07394d184b3e1fbf252a736f03f8be57e6a3db96d905e0456668973deb7231',
    'benchmark_plugins/avavla.py': '23747dab31d62e00a6cac98eeff9fd0a506cacd5d5cdc9ecb547ec4d756b1474',
    'benchmark_plugins/octo.py': 'fd02e8932f377a6e6118e5153b4dcba38c139addeb4955180c40b1c918946fc0',
    'benchmark_plugins/factories.py': '638a588c46082f7396f4709300baea3cc7f51c15068ab09506baf23dfc17a2b7',
    'libero/libero/benchmark/models/intact_zero_adapter.py': '97501c4e12b133851d5712415554b20769c2da3e8fc1bd06d2659f5d6b447ebb',
}
CORE = 'b569678945fcdd2394b6f960a8ba5600da74ed03ca13ebea263a59403e89bf4f'
EXISTING = {'molmoact2_libero': 'molmo', 'tbdvla': 'tbd'}
REVIEW = {
    'tbdvla': ('reference', 'registered_tbd'),
    'molmoact2_libero': ('reference', 'registered_molmo'),
    'smolvla': ('candidate', 'external_030_fixed_10'),
    'cogact': ('candidate', 'fixed_dexbotic_front_only'),
    'pi05': ('candidate', 'pin_openpi_params_and_statistics'),
    'pi0_fast': ('candidate', 'pin_openpi_fast_statistics_and_codec'),
    'openvla_oft': ('transfer_rule_required', 'suite_unnormalization'),
    'univla': ('transfer_rule_required', 'suite_checkpoint'),
    'groot_n1': ('transfer_rule_required', 'suite_backend'),
    'intact_zero': ('unsupported', 'closed_task_index_and_action_feedback'),
    'ava_vla': ('transfer_rule_required', 'suite_statistics_and_history'),
    'octo_libero': ('transfer_rule_required', 'suite_statistics_and_history'),
}
SMOL = dict(policy='9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8',
            adapter='be7fa4ac8a4444800791a15b41d3e5d184e3a39673616dbb97cd94bb63b6f97a', reset_seed=60500)


def pinned(path, pin):
    raw = path.read_bytes().replace(b'\r\n', b'\n')
    need(gate.digest(raw) == pin, 'reviewed source changed: ' + path.name)
    return raw


def previous():
    pinned(SHARED/'codex-030-benchmark-execution/smolvla_external.py', SMOL['adapter'])
    old = SHARED/'codex-031-atlas'
    s = gate.load(pinned(old/'clean_schedule.json', 'faca67c1f3a2de3422f7127f33c4286da3dbe466385c5ca1b3091f33a99a3e5f'))
    smoke = gate.load(pinned(old/'policy_smoke.json', 'd6c7ce1193b13310c2957355cbcd82d0e20cb6a2bac6da42eb3d2aaaf3051b15'))
    final = gate.load(pinned(old/'clean_panel.json', '2dcca430a1b91820dd8d5185d88de7becc65fff6eb17f5be6175ef354b9b31bf'))
    before = {r['key'] for r in smoke['rows']}
    clean = {r['key'] for r in smoke['rows'] if r['condition'] == 'clean'}
    after = {r['key'] for r in final['new_rows']}
    requests = {r['request_id'] for r in s['plan']['items']}
    need(s['identity'] == SMOL and s['plan']['budget'] == 280 and final['plan_sha256'] == s['plan_sha256']
         and clean == set(s['reused']) and after == set(s['new']) and not before & after
         and (len(clean), len(before), len(after), len(requests)) == (4,15,16,20), 'previous Smol panel')
    return requests, before | after


def subset(pilot, full):
    need(set(pilot) < set(full) and len(pilot) == 12 and len(full) == 410 and
         all(gate.encode(row) == gate.encode(full[k]) for k, row in pilot.items()), 'different pilot')
    need(Counter(r['task']['arena'] for r in pilot.values()) == dict.fromkeys(
        ('main', 'living', 'study', 'kitchen', 'floor', 'coffee_table'), 2), 'missing workspace')
    first = {}
    for row in full.values():
        t = row['task']
        first.setdefault(t['arena'], t['start_id'])
    need(list(pilot) == [k for k,r in full.items() if r['task']['start_id'] in first.values()], 'reselected')


def check_core_contracts(core):
    # Historical consumption only; never use these cards as new-session receipts.
    seen = {}
    for model, ref in core.items():
        folder = 'codex-024-b3/ten_policy' if model in EXISTING else 'vla-diag-multimodel-and-pace'
        doc = gate.load((SHARED/folder/f'diagnostic_card_{model}.json').read_bytes())
        pin = doc.pop('card_sha256')
        raw = json.dumps(doc, sort_keys=True, separators=(',',':'), ensure_ascii=False, allow_nan=False).encode()
        need(gate.digest(raw) == pin == ref['card_sha256'] and doc['model_id'] == model, 'old card')
        ic = doc['interface_contract']
        need(ic['control_hz'] == 20, 'clock')
        seen[model] = (ic['native_replan_horizon'], ic['rgb_views'], ic['uses_proprio'], ic['uses_language'])
    return seen


def report():
    for path, pin in SOURCES.items():
        pinned(ROOT/path, pin)
    core = gate.load(pinned(SHARED/'codex-024-b3/ten_policy/ledger.json', CORE))['models']
    need(set(core) == set(REVIEW)-{'ava_vla','octo_libero'} and len(core) == 10, 'Core model set')
    check_core_contracts(core)
    prior, claimed = previous()
    pilot, full = entry.inventory('pilot'), entry.inventory('full')
    subset(pilot, full)
    need(prior.isdisjoint(full), 'older single request reused')
    data = native.source()
    ledger = native.select(data, 'full')
    rows = {}
    for model, (decision, reason) in REVIEW.items():
        row = dict(source='core' if model in core else 'plugin', decision=decision, reason=reason,
                   referenced=None, score=None)
        if model in EXISTING:
            policy = EXISTING[model]
            profile = data['profiles'][policy]
            keys = entry.index_keys(full, profile['identity'])
            for req, key in keys.items():
                group, old = ledger[policy][req]
                need(old['key'] == key and key not in claimed and entry.kit.measured(old) == full[req]['expected']
                     and native.bind(full[req], group, old, profile)['status'] == 'complete_panel', 'reference drift')
                claimed.add(key)
            row['referenced'] = dict(pilot=len(pilot), full=len(full), keys=native.digest(keys))
        rows[model] = row
    new = entry.preview(full, SMOL, claimed)
    keys = entry.preview(pilot, SMOL, claimed)['keys']
    need(all(new['keys'][k] == v for k,v in keys.items()) and len(claimed) == 851, 'identity collision')
    return dict(schema='atlas-policy-entry-v1', pilot=entry.PILOT, full=entry.FULL, core_source=CORE,
                review=SOURCES, decisions=Counter(r['decision'] for r in rows.values()), models=rows,
                prior_smol=dict(all_keys=31, clean=20, common=0), smol=dict(identity=SMOL, horizon=10,
                    full_keys=native.digest(new['keys']), jobs=[dict(request=k,key=v) for k,v in keys.items()]),
                scores=None, issued=0, authorized=False)


if __name__ == '__main__':
    doc = report()
    path = HERE/'entry.json'
    data = gate.encode(doc) + b'\n'
    if sys.argv[1:] == ['--freeze']:
        with path.open('xb') as f:
            f.write(data)
    need(sys.argv[1:] in ([], ['--freeze']) and path.read_bytes().replace(b'\r\n',b'\n') == data, 'entry changed')
    print(native.digest(doc), doc['decisions'], doc['smol']['full_keys'])
