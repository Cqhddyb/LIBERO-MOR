"""Frozen extension: 12 source states, shared controls across perturbations."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
ROOT = SHARED.parents[1]
for folder in [ROOT, ROOT / 'scripts', SHARED / 'codex-039-pi05-openpi-compat',
               SHARED / 'codex-041-full-process-diagnostic-card',
               SHARED / 'codex-057-v2-pi05-real-paired-pilot',
               SHARED / 'codex-093-pi05-independent-physical-checker',
               SHARED / 'codex-095-pi05-language-independent-checker',
               SHARED / 'vla-diag-four-suite-core-probes']:
    sys.path.insert(0, str(folder))
from language_independent_checker import FROZEN, SOURCE, digest, require, text_hash

EXPERIMENT = 'codex-096-pi05-fixed-horizon-paired'
SUITES = {'libero_spatial': 220, 'libero_object': 280, 'libero_goal': 300, 'libero_10': 520}
SEED_NAMESPACE = 'pi05-codex068-language-paraphrase-r5'
CHECKPOINT = 'd9104dfdea46eca2fadf05ec7fc478b19d39b19aa8dfda0e6adedcd6d6b6efac'
OPENPI = '215abfb217dbac7d5f1273282331b9b1866c0479'
CONDITIONS = {'clean': None, 'paraphrase': 'easy', 'ambiguous_instruction': 'medium',
              'motion_blur': 'medium', 'action_delay': 'medium', 'action_execution_noise': 'medium',
              'object_dynamics': 'medium', 'proprio_dropout_zero': 'medium'}
PLAN = HERE / 'plan.json'


def source_rows():
    require(text_hash(SOURCE) == FROZEN, 'source manifest drift')
    doc = json.loads(SOURCE.read_bytes())
    require(doc['seed'] == 2026, 'simulator seed drift')
    out = {}
    for e in doc['entries']:
        task, suite = e['task_id'], e['suite']
        require(suite in SUITES and not (suite == 'libero_object' and task >= 7), 'unapproved source task')
        if task not in (0, 1, 2) or e['seed_index'] != 0 or CONDITIONS.get(e['kind']) != e['severity_label']:
            continue
        key = (suite, task, e['kind'])
        require(key not in out and e['max_steps'] == SUITES[suite], 'duplicate or horizon drift')
        out[key] = e
    return out


def plan():
    entries = source_rows()
    rows = []
    for suite, horizon in SUITES.items():
        for task in range(3):
            ref = entries[suite, task, 'paraphrase']
            init = ref['init_state_id']
            token = f'mrb-policy-seed-v1|{SEED_NAMESPACE}|{suite}|{task}|0|{init}'
            seed = int.from_bytes(sha256(token.encode()).digest()[:4], 'big')
            pair = f'{suite}-{task:02d}-i{init:02d}'
            for cond, severity in CONDITIONS.items():
                e = ref if cond == 'clean' else entries[suite, task, cond]
                require(all(e[k] == ref[k] for k in ('bddl_file','init_states_file','init_state_id','task_name')),
                        'pairing mismatch')
                rows.append(dict(id=f'{pair}-{cond}', pair=pair, condition=cond, severity=severity,
                                 suite=suite, task_id=task, init_state_id=init, policy_seed=seed,
                                 variant_id=e['variant_id'], episode=e['episode'], horizon=horizon,
                                 status='NC' if cond == 'proprio_dropout_zero' else 'planned'))
    return {'experiment': EXPERIMENT, 'source_manifest_sha256': FROZEN, 'openpi_revision': OPENPI,
            'checkpoint_digest': CHECKPOINT, 'control_hz': 20, 'settle': 10, 'replan': 5,
            'seed_namespace': SEED_NAMESPACE, 'condition_hidden': True,
            'weak_rule': {'hold_steps': 10, 'max_peak_m': 0.02, 'max_peak_deg': 15,
                          'no_terminal_target_contact': True}, 'rows': rows}, entries


def load():
    doc, entries = plan()
    require(doc == json.loads(PLAN.read_bytes()), 'unregistered plan')
    return doc, {e['variant_id']: e for e in entries.values()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze', action='store_true')
    if parser.parse_args().freeze:
        with PLAN.open('x', newline='\n') as f:
            json.dump(plan()[0], f, indent=2, sort_keys=True)
            f.write('\n')
    doc, _ = load()
    print(digest(doc), len(doc['rows']), sum(r['horizon'] for r in doc['rows'] if r['status'] == 'planned'))
