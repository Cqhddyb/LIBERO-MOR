"""Organizer projection from the originally committed 10 gates and 67 Core shards.

Input: {exact_name: bytes}. No search, network or writes; no action/image exports.
"""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-486-core-request-transfer'))
import evidence486 as src
from evidence486 import history, a, need, pin, decode
import vla_diag_recovery_clock as rc

FIELDS = ['same_handover', 'shift_step', 'shift_xy', 'stable_any_after_shift', 'signed_regrasp_steps',
          'clean_flags', 'shift_flags', 'slip_flags']


def header(plan):
    return dict(version='core-recovery-supplement-v1', manifest=a.MANIFEST_HASH, ledger=history.LEDGER,
                events=history.PROJECTION_SHA, verified=5255, groups=list(plan), fields=FIELDS,
                flags=['relaxed', 'other_run3'])


def extract(raw):
    core, ledger, firsts = src.sources()
    need(core == rc.overlap.manifest(), 'manifest drift')
    plan = rc.schedule(core)
    files = src.filenames(firsts)
    src.verify_bytes(raw, files, ledger, firsts)
    count, models = 0, {}
    hands = {g: set() for g in plan}
    for mid in history.MODELS:
        rows = src.verify_files(raw, files[mid], mid, core, ledger[mid], firsts[mid])
        count += len(rows)
        model = models[mid] = []
        for group, specs in plan.items():
            triple = [rows[spec['episode_id']] for spec in specs]
            model.append(rc.project(specs, triple))
            hands[group].add(triple[0]['handover_state_sha256'])
    need(count == 5255 and len(models) == 10, 'incomplete participant set')
    return dict(**header(plan), common_start=[len(v) == 1 for v in hands.values()], models=models)
