"""End-to-end run reader tests use only synthetic temporary self-checks."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit503
import recount503 as r
from test_sensors import grid
from vla_diag_stages import observe

v = r.rc.overlap.core
CLI = Path(r.rc.__file__)


def artificial(variant=0, *, mismatched=False):
    card, rows = grid()
    for row in rows:
        row.update(cpu_replay_passed=True, cpu_terminal_state_exact=True)
        i = row['init_index']
        if mismatched and i == 0:
            row['handover_state_sha256'] = 'f'*64
        if row['probe'] == r.rc.SHIFT:
            row['probe_events'].update(c3a_triggered=True, c3a_trigger_step=1,
                    c3a_applied_shift=[.08 if variant == 0 or i else -.08, 0], c3a_regrasp_after_shift=True)
        if row['probe'] == r.rc.SLIP:
            row['probe_events']['c3b_reaction_steps'] = [60+variant, 20, None, None, None][i]
    card['provenance']['ledger_sha256'] = str(variant)*64
    card['card_sha256'] = str(variant+1)*64
    return card, rows


def write_example(root, variant):
    card, rows = artificial(variant)
    checks = [dict(episode_id=x['episode_id'], passed=True, handover_match=True, score_match=True,
                   terminal_state_exact=True) for x in rows]
    n = len(rows)
    v.save(root/'replay.json', dict(model_id=v.Client.model_id, n_replayed=n, n_passed=n,
                                   n_terminal_state_exact=n, replays=checks))
    (root/'episodes.jsonl').write_bytes(b''.join(json.dumps(x).encode()+b'\n' for x in rows))
    meta = dict(card['provenance'], ledger_sha256=v.digest(root/'episodes.jsonl'),
                replay_sha256=v.digest(root/'replay.json'))
    v.save(root/'run.json', meta)
    v.save(root/'card.json', v.rebuild(root))


class Report(unittest.TestCase):
    def test_independent(self):
        original = r.build()
        self.assertEqual(r.pin(original), r.pin(r.decode(r.REFERENCE.read_bytes())))
        audit503.verify(original)
        actor = next(iter(original['models']))
        for key in ('individual', 'common', 'support'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                data = deepcopy(original)
                if key == 'individual':
                    data['models'][actor]['slip']['windows']['60']['censored'] += 1
                elif key == 'common':
                    data['common_windows']['60']['all']['models'][actor] = {'hit': 0}
                else:
                    data['common_start'].append('extra')
                audit503.verify(data)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = [Path(tmp)/str(i) for i in range(2)]
            for i, path in enumerate(roots):
                path.mkdir()
                write_example(path, i)
            cmd = [sys.executable, '-B', '-I', str(CLI), '--out', *map(str, roots)]
            data = json.loads(subprocess.check_output(cmd))
            block = data['common_windows']['60']
            self.assertEqual((block['all']['n'], block['all_clean']['n']), (24, 8))
            self.assertEqual(sorted(z['hit'] for z in block['all']['models'].values()), [8, 16])
            self.assertEqual({x['n'] for x in block['all']['omit_task'].values()}, {21})
            self.assertEqual({x['n'] for x in block['all_clean']['by_task'].values()}, {1})
            self.assertEqual(len(data['same_shift']), 32)
            self.assertIn('full observation through H+60: 24', r.report.text(data))
            (roots[0]/'replay.json').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError, 'Artifact changed'):
                r.rc.verified(roots[0])

    def test_shared_subset(self):
        d = r.report.from_runs([artificial(0), artificial(1, mismatched=True)])
        self.assertEqual(len(d['common_start']), 32)
        b = d['common_windows']['60']
        self.assertEqual(b['all']['n'], 16)
        self.assertEqual(b['all_clean']['n'], 0)
        self.assertTrue(all(x is None for x in b['all_clean']['models'].values()))
        for doc in d['models'].values():
            self.assertEqual(doc['overall']['n'], 40)
            self.assertEqual(doc['slip']['confirmed']['lost'], 8)
            self.assertEqual(doc['slip']['regrasp_without_relift']['strict'], 8)

    def test_no_shortcuts(self):
        run = artificial()
        with self.assertRaisesRegex(ValueError, 'same episode ledger'):
            r.report.from_runs([run, run])
        for case in ('missing', 'duplicate', 'smoke', 'different', 'missing_delay'):
            card, rows = deepcopy(run)
            with self.subTest(case=case), self.assertRaises((ValueError, KeyError)):
                if case == 'missing':
                    rows.pop()
                if case == 'duplicate':
                    rows.append(rows[-1])
                if case == 'smoke':
                    card['provenance']['split'] = 'smoke'
                if case == 'different':
                    next(x for x in rows if x['probe'] == r.rc.SHIFT)['handover_state_sha256'] = 'd'*64
                if case == 'missing_delay':
                    del next(x for x in rows if x['probe'] == r.rc.SLIP)['probe_events']['c3b_reaction_steps']
                r.report.from_runs([(card, rows)])

    def test_bad_projection(self):
        plan = r.rc.schedule(r.rc.overlap.manifest())
        _, rows = artificial()
        by_id = {x['episode_id']: x for x in rows}
        specs = next(iter(plan.values()))
        triple = [by_id[x['episode_id']] for x in specs]
        events = [observe(row) for row in triple]
        side = r.rc.project(specs, triple)
        for i, value in [(0, 1), (2, [.09,0]), (4, 9999), (6, [1, False]), (7, [True])]:
            bad = deepcopy(side)
            bad[i] = value
            with self.subTest(i=i), self.assertRaises(ValueError):
                r.report.trial(specs, events, triple[2]['probe_events'], bad)
