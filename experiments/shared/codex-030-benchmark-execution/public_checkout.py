"""Verify the documented CPU examples using only named, committed files in an empty tree.

Run against a trusted checkout. This checks packaging dependencies, not OS isolation,
a separate Python installation, an anonymous release, or a new physical replay.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SHARED = 'experiments/shared/'
D = SHARED+'codex-030-benchmark-execution/'
SMOKE = SHARED+'codex-029-user-benchmark/smoke/'
FIXTURE = 'ef5466faffa57496445a5e5e294c2aaa86902d9b2e18c1fe1a9f7eaf7d57cf2e'
OPTIONAL = {D+'factor_projection.json', D+'factor_card.md'}  # Publication checked by acceptance.py.


def files():
    required = {'scripts/vla_diag'+suffix+'.py' for suffix in (
        '', '_attempt_changes', '_attempts', '_binding', '_compare', '_example', '_history', '_motion',
        '_report', '_route', '_route_opportunities', '_rulecheck', '_sensors', '_stages', '_worker')}
    for prefix in (SMOKE, D+'smoke/', D+'motion_smoke/'):
        required.update(prefix+name for name in ('card.json', 'episodes.jsonl', 'replay.json', 'run.json'))
    for folder, names in {
        'codex-021': 'pi_worker.py', 'codex-022': 'bridge_v2.py', 'codex-024-rua': 'tool_pace.py',
        'codex-027-rua-dev': 'audit_dev.py run_dev.py supervisor.py',
        'codex-028-rua-fork': 'audit_fork.py fork.json routing.py run_fork.py',
        'gemini-001': 'audit_confounds.py',
        'stage8-smolvla-onmanifold-bootstrap': ('onmanifold_clean_retention.csv onmanifold_core48.csv '
                                               'onmanifold_e0_160.csv'),
        'stage8b-prefix-complete': ('audit_receipts.py clean_only.py prefix_inputs.py run_prefix_arm.py '
                                   'test_published_receipts.py inputs_2026-12-24.json training_2026-12-24.json '
                                   'clean_only.json partial_replay.json sensitivity.json'),
        'vla-diag-four-suite-core-probes': ('auditable_verifier.py core_spec.py diagnostic_card.py '
                                            'manifest_vla_diag_core_v1.json motion_trace.py'),
        'vla-diag-multimodel-and-pace': 'expansion_contract.py expansion_pins.json pace_engine.py',
    }.items():
        required.update(SHARED+folder+'/'+name for name in names.split())
    required.update(D+name for name in '''
        acceptance.py attempt_change_witness.py change_witness.py changes_panel.py core_recount.py
        dev_corpus.py dev_home.py dev_home_wait.py dev_views.py dev_visibility.py external_card.md
        external_core.json external_projection.py external_sensors.md factor_binding.py factor_binding_witness.py
        factor_card.py factor_data.py factor_eval_spec.py factor_integrity.py factor_model.py factor_policy.py
        factor_rollout_audit.py factor_spec.py factor_statistics.py factor_train.py factor_training.json factor_witness.py
        history_2b.json history_8b.json history_capture.py history_probe.py motion_core.json motion_projection.py
        motion_witness.py policy_changes.json retention_projection.py route_2b.json route_8b.json rule_controls.py
        rules_2b.json rules_8b.json smolvla_external.py
    '''.split())
    return required


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(*args, data=None):
    return subprocess.run(['git', '--no-replace-objects', '--literal-pathspecs', *args], cwd=ROOT,
                          input=data, stdout=subprocess.PIPE, timeout=60, check=True,
                          env=dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0')).stdout


def committed(revision):
    required = files()
    names = required | OPTIONAL
    tree = git('ls-tree', '-z', revision, '--', *sorted(names))
    entries = {}
    for item in tree.split(b'\0'):
        if not item:
            continue
        meta, name = item.decode('ascii').split('\t')
        mode, kind, oid = meta.split()
        require(mode in ('100644', '100755') and kind == 'blob' and name in names and name not in entries,
                'Unexpected entry: '+name)
        entries[name] = oid
    require(required <= entries.keys(), 'Not committed: '+str(sorted(required-entries.keys())))
    for name in OPTIONAL - entries.keys():
        require(not (ROOT/name).exists() and not (ROOT/name).is_symlink(), 'Uncommitted publication: '+name)
    # Reading only these blobs avoids Git filters, ambient line ending conversions and whole-tree exports.
    stream = io.BytesIO(git('cat-file', '--batch', data=''.join(x+'\n' for x in entries.values()).encode()))
    content = {}
    for name, oid in entries.items():
        actual, kind, size = stream.readline().decode('ascii').split()
        require((actual, kind) == (oid, 'blob'), 'Different Git object: '+name)
        raw = stream.read(int(size))
        require(len(raw) == int(size) and stream.read(1) == b'\n', 'Incomplete blob: '+name)
        local = ROOT/name
        require(local.is_file() and not local.is_symlink() and local.resolve().is_relative_to(ROOT),
                'Missing or linked file: '+name)
        require(local.read_bytes().replace(b'\r\n', b'\n') == raw.replace(b'\r\n', b'\n'),
                'Commit local changes before checking: '+name)
        content[name] = raw
    require(not stream.read(), 'Extra bytes after Git objects')
    return content


def run(root, *args):
    env = {k: v for k,v in os.environ.items() if not k.startswith(('PYTHON','LIBERO_','DIAG_'))}
    env.update(CUDA_VISIBLE_DEVICES='', PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1')
    return subprocess.run([sys.executable, *args], cwd=root, env=env, stdout=subprocess.PIPE,
                          timeout=120, check=True).stdout


def digest(doc):
    return sha256(json.dumps(doc, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def summary(root, available):
    args = [D+'acceptance.py', '--json'] + (['--available'] if available else [])
    try:
        doc = json.loads(run(root, *args))
        code = 0
    except subprocess.CalledProcessError as error:
        if error.returncode != 2 or available or not error.stdout:
            raise
        doc, code = json.loads(error.stdout), error.returncode
    pending = doc['unpublished']
    require(doc['schema'] == 'codex-030-public-acceptance-v1' and doc['official'] is False and
            doc['physics_repeated'] is False and doc['all_public_checks_present'] is (not pending) and
            code == (2 if pending and not available else 0), 'Unexpected acceptance status')
    return doc


def verify(available=False):
    revision = git('rev-parse', '--verify', 'HEAD^{commit}').decode('ascii').strip()
    content = committed(revision)
    with tempfile.TemporaryDirectory(prefix='vla diag public ') as tmp:
        clean = Path(tmp)
        for name, data in content.items():
            path = clean/name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as f:
                f.write(data)
        cli = 'scripts/vla_diag.py'
        plan = json.loads(run(clean, cli, 'check', '--adapter', 'scripts/vla_diag_example.py', '--split', 'core'))
        require(plan['split'] == 'core' and plan['nc'] == {} and plan['physical_runs'] == 0 and
                plan['applicable'] == sum(plan['probes'].values()) == 560 and
                plan['adapter']['file_sha256'] == sha256(content['scripts/vla_diag_example.py']).hexdigest(),
                'Unexpected interface plan')
        smoke = run(clean, cli, 'verify', '--out', SMOKE).decode('utf8').splitlines()
        require(smoke[-1] == 'Rebuilt '+FIXTURE+' from ledger, not a new physics replay', 'Smoke fixture drift')
        doc = summary(clean, available)
    require(digest(doc) == digest(summary(ROOT, available)), 'Clean and local results differ')
    require(git('rev-parse', 'HEAD').decode('ascii').strip() == revision, 'HEAD changed during verification')
    return dict(revision=revision, committed_files=len(content), interface_requests=plan['applicable'],
                files_sha256=digest({name:sha256(data).hexdigest() for name,data in content.items()}),
                smoke_card=FIXTURE, physical_runs=0, acceptance_sha256=digest(doc),
                verified=sorted(doc['public_checks']), pending=doc['unpublished'], official=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--available', action='store_true', help='Allow only explicitly unpublished panels')
    args = parser.parse_args()
    report = verify(args.available)
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    raise SystemExit(2 if report['pending'] and not args.available else 0)
