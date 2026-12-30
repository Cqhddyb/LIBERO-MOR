import json
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import account335 as a
from history335 import entry


def fixture(i, first=0, second=0):
    due = 48-2*first-second
    grants = dict(positions=16, maximum_blocks=48, first_invalid=first, second_invalid=second,
                  issued=due, returned_on_tick=due, unissued_after_invalid=48-due,
                  by_boundary=[16, 16-first, 16-first-second], complete_paths=16-first-second)
    calls = dict(count=48-first, distinct=44-first, repeat=4, exchange_ns=70,
                 service_within_exchange_ns=50, pure_compute_ns=None)
    intervals = dict.fromkeys(a.STAGES, 10)
    intervals['online_including_setup'] = 200+i
    ids = {k: a.pin([i, k]) for k in ('plan', 'receipt', 'ledger', 'worker')}
    return dict(schema='tabletop-block-verified-v1', participant='8B', parent=a.PARENTS['8B'],
                positions=16, block=i, grants=grants, ticks=280*due, sim_ns=14_000_000_000*due,
                control_wall_ns=100+i, wait_ns=80, calls=calls, intervals_ns=intervals,
                participant_score=None, **ids)


def manifest(rows):
    blocks = [dict(block=r['block'], plan=r['plan'], receipt=r['receipt'], report=a.pin(r)) for r in rows]
    return dict(schema='rua-accounting-prefix-v1', participant='8B', parent=a.PARENTS['8B'], blocks=blocks)


def run(rows):
    doc = manifest(rows)
    return a.account(doc, a.pin(doc), rows)


class TestAccounting(unittest.TestCase):
    def test_refusals_are_not_missing_returns(self):
        r = run([fixture(0, 2, 3)])
        self.assertEqual(r['grants']['issued'], 41)
        self.assertEqual(r['grants']['unissued_after_invalid'], 7)
        self.assertEqual(r['calls']['count'], 46)
        self.assertEqual(r['ticks'], 11480)
        self.assertIsNone(r['score'])
        self.assertEqual(run([fixture(0, 16)])['grants']['by_boundary'], [16, 0, 0])

    def test_nested_nanoseconds_telescope(self):
        r = run([fixture(0), fixture(1)])
        self.assertEqual(sum(r['disjoint_ns'].values()), 521)
        self.assertEqual(r['wall']['control']['sim_per_wall'], 1344e9/201)
        self.assertEqual(r['disjoint_ns']['wait_outside_exchange'], 20)
        self.assertEqual(r['disjoint_ns']['control_outside_wait'], 41)
        self.assertEqual(r['wall']['manager_including_verification']['wall_minus_sim_ns'], 521-1344e9)
        self.assertIsNone(r['calls']['pure_compute_ns'])

    def test_no_score_even_if_full(self):
        r = run([fixture(i) for i in range(40)])
        self.assertEqual(r['grants']['positions'], 640)
        self.assertIsNone(r['score'])

    def test_prefix_and_length(self):
        for keys in [[], [1], [0, 2], [1, 0], [0, 0], list(range(41))]:
            with self.assertRaises(ValueError):
                run([fixture(i) for i in keys])
        doc = manifest([fixture(0), fixture(1)])
        with self.assertRaises(ValueError):
            a.account(doc, a.pin(doc), [fixture(0)])

    def test_wrong_enrollment_or_duplicate(self):
        for k in ('receipt', 'plan', 'worker', 'ledger'):
            row = fixture(1)
            row[k] = fixture(0)[k]
            with self.assertRaises(ValueError):
                run([fixture(0), row])
        for key, value in [('parent', a.PARENTS['2B']), ('participant', '2B'), ('participant_score', 0),
                           ('ticks', 0), ('sim_ns', 100), ('block', False), ('positions', 16.0)]:
            with self.assertRaises(ValueError):
                run([dict(fixture(0), **{key: value})])

    def test_semantics_even_under_new_hash(self):
        for part, field, value in [('grants', 'returned_on_tick', 47), ('grants', 'first_invalid', False),
                                    ('grants', 'by_boundary', [16, 15, 17]), ('grants', 'second_invalid', 17),
                                    ('grants', 'unissued_after_invalid', 4), ('calls', 'count', 47),
                                    ('calls', 'repeat', 2), ('calls', 'pure_compute_ns', 0),
                                    ('calls', 'exchange_ns', 81), ('calls', 'service_within_exchange_ns', 71),
                                    ('intervals_ns', 'independent_replay', -1),
                                    ('intervals_ns', 'online_including_setup', 99)]:
            row = fixture(0)
            row[part][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                run([row])

    def test_trust_is_external(self):
        row = fixture(0)
        doc = manifest([row])
        seal = a.pin(doc)
        row['control_wall_ns'] += 1
        with self.assertRaises(ValueError):
            a.account(doc, seal, [row])
        with self.assertRaises(ValueError):
            a.account(manifest([row]), seal, [row])

    def test_only_pinned_reports(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)/'8b-00'
            folder.mkdir()
            row = fixture(0)
            doc = manifest([row])
            path = folder/'report.json'
            path.write_text(json.dumps(row))
            (Path(td)/'8b-01').write_bytes(b'not a report')
            self.assertEqual(a.inspect(folder.parent, doc, a.pin(doc)), run([row]))
            path.write_bytes(b'{"a":1,"a":2}')
            with self.assertRaises(ValueError):
                a.read(path)

    def test_log_binding(self):
        r = fixture(1)
        ref = 'codex-332-rua-tabletop-transfer/receipts/8b-01/report.json'
        line = f"块 `{r['plan']}` [报告]({ref}) `{a.pin(r)}`，独立凭证 `{r['receipt']}`。"
        self.assertEqual(entry(1, line), manifest([r])['blocks'][0])
        for bad in [line+'\n'+line, line.replace('8b-01', '8b-02'), line.replace('独立凭证', '关闭')]:
            with self.assertRaises(ValueError):
                entry(1, bad)


if __name__ == '__main__':
    unittest.main()
