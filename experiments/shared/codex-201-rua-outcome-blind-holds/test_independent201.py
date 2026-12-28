"""Validate the event reader without generating trials or inferring an incomplete score."""
import unittest

import independent201 as t


class Reader(unittest.TestCase):
    def test_assignment_from_inventory(self):
        expected = t.allocation(next(t.HERE.parent.glob('codex-177-*/')))
        rows = t.get(t.HERE/'plan.json')['anchors']
        self.assertEqual(expected,[(m['scene'],m['init'],m['goal'],m['source']) for m in rows])
        self.assertEqual(len({x[:2] for x in expected}),68)

    def test_no_gate_rows_in_physical_inventory(self):
        for k,n in [(177,424),(182,456)]:
            docs = list(t.measurements(next(t.HERE.parent.glob(f'codex-{k}-*/'))))
            self.assertEqual(len(docs),n)
            self.assertEqual(len({r['ticket']['slot'] for r in docs}),n)

    def test_file_commitments_include_exactly_one_lf(self):
        for n,policy,count in [(177,'tbd',424),(182,'molmo',456)]:
            directory = next(t.HERE.parent.glob(f'codex-{n}-*/'))
            expected = t.get(t.HERE/'plan.json')['cards'][policy]
            raw = (directory/'card.json').read_bytes().replace(b'\r\n',b'\n')
            card = t.pinned_card(raw,expected)
            self.assertEqual(card,t.pinned_card(raw[:-1]+b'\r\n',expected))
            self.assertRaises(ValueError,t.pinned_card,raw,t.pin(card))
            for altered in (raw[:-1],raw+b'\n',b' '+raw):
                self.assertRaises(ValueError,t.pinned_card,altered,expected)
            self.assertEqual(len(list(t.first_receipts(directory,expected))),count)

    def test_recount_on_one_component_not_whole_scene(self):
        end = dict(horizon=560,terminal_contact_steps=0,strict=False)
        record = dict(endpoint=dict(window=['3'*10,'1'*10,'3'*9+'2','0'*10]),process=dict(terminal=end))
        self.assertTrue(t.result(record,'ap',560)['supported'])
        self.assertEqual(t.result(record,'ar',560),dict(strict=True,supported=False,window='1'*10,contact=False))
        self.assertFalse(t.result(record,'bp',560)['strict'])
        end['terminal_contact_steps'] = 1
        self.assertFalse(t.result(record,'ap',560)['strict'])
        self.assertRaises(ValueError,t.result,record,'ap',280)

    def test_both_directions_of_change(self):
        good = dict(strict=True,supported=True,first_strict=20)
        bad = dict(strict=False,supported=False,first_strict=40)
        d = t.stats([(good,bad),(bad,good)])
        self.assertEqual(d['ever_strict_before'],2)
        self.assertEqual(d['strict'],dict(retained=0,lost=1,gained=1,neither=0,before=1,after=1))
