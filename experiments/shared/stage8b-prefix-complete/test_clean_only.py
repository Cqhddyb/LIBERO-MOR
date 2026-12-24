"""Clean-only reports must not acquire a diagnostic pass flag or guessed diagnostic counts."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clean_only as clean
from test_audit_receipts import fake_receipts


class CleanTest(unittest.TestCase):
    def test_all_sources_closed_before_aggregation(self):
        train, _ = fake_receipts()
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            (w/'logs').mkdir()
            (w/'clean_retention').mkdir()
            log = w/'logs/queue01.log'
            log.write_text('')
            with self.assertRaises(ValueError):
                clean.project(w)
            for i, (arm, t) in enumerate(train.items()):
                d = dict(schema='claude-004-clean-retention-v1', arm=arm, sealed_holdout_touched=False,
                         unsealed_tasks=37, horizon=10, seeds_per_task=5, weights_sha256=t['final_weights_sha256'],
                         overall=dict(total=185, success=148, sr=0.8), by_suite={}, by_task={})
                for suite, n in clean.SIZES.items():
                    d['by_suite'][suite] = dict(total=5*n, success=4*n, sr=0.8)
                    d['by_task'][suite] = {f'private_{j}': dict(task_id=j, total=5, success=4, sr=0.8) for j in range(n)}
                f = w/'clean_retention'/f'{arm}.json'
                f.write_text(json.dumps(d))
                with log.open('a') as out:
                    out.write(f'2026-12-25 completed gpu={i} clean {arm} \n')
            projected = clean.project(w)
            self.assertNotIn('private_', json.dumps(projected))
            for r in clean.summarize(projected, train).values():
                self.assertEqual((r['success'], r['clean_shortfall']), (148, 0))
                self.assertNotIn('original_a_n', r)
                self.assertNotIn('formal_gate', r)
            d['by_task']['libero_object']['private_6']['task_id'] = 7
            f.write_text(json.dumps(d))
            with self.assertRaises(ValueError):
                clean.project(w)

    def test_clean_replay_binding(self):
        train, replay = fake_receipts()
        rows = {arm: {k: d[k] for k in ('clean_n','clean_success','clean_per_task','final_sha256')}
                for arm, d in replay['arms'].items()}
        for i, row in enumerate(rows.values()):
            row['receipt_sha256'] = f'{i:064x}'
        self.assertEqual(clean.summarize(rows, train), clean.summarize(rows, train, replay))
        replay['arms']['prefix_drop_6p25']['clean_success'] -= 1
        with self.assertRaises(ValueError):
            clean.summarize(rows, train, replay)
