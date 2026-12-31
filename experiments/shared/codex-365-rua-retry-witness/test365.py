"""Negative controls and already published evidence. No model or simulator is run."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_retry_trace as trace


def example(i):
    question = trace.panel.b.inputs()[i][0]
    folder = trace.exchange.PANEL/'receipts'/f'8b-{i//16:02d}'
    row = trace.panel.large.read(folder)[0]['records'][i%16]
    start = 4*(i//2)
    controls = trace.panel.receive.reference()[start:start+4]
    return deepcopy((question, row, controls))


class TestRetryAudit(unittest.TestCase):
    def test_mapping_preserves_executed_destination_not_requested_goal(self):
        for initial, original in [('ap-br','true'), ('ar-bp','false')]:
            other = 'false' if original=='true' else 'true'
            self.assertEqual(trace.route('false', original, initial), ('keep','keep'))
            self.assertEqual(trace.route('false', other, initial), ('reroute_b','reroute_b'))
            self.assertEqual(trace.route('true', original, initial), ('regrasp_a','keep'))
            self.assertEqual(trace.route('true', other, initial), ('both','reroute_b'))
        for args in [('INVALID','true','ap-br'),('true','INVALID','ar-bp'),('true','true','other')]:
            with self.assertRaises(ValueError):
                trace.route(*args)

    def test_forged_host_outcome_is_not_a_witness(self):
        q, r, bank = example(7)
        r['receipt']['outcome']['witnessed'] = True
        with self.assertRaises(ValueError):
            trace.review(q, r, bank)

    def test_partial_or_changed_physical_tape(self):
        q, r, bank = example(5)
        for incomplete in (bank[:3],bank[::-1],bank[:2]+bank[:2]):
            with self.assertRaises(ValueError):
                trace.review(q, r, incomplete)
        physical = bank[3]['physical']
        physical['streams']['atoms']['ap'] = physical['streams']['atoms']['ap'][:-1]
        bank[3]['replay'] = trace.pin(physical)
        with self.assertRaises(ValueError):
            trace.review(q, r, bank)

    def test_cross_slot_terminal_and_replay_rejected(self):
        q, r, bank = example(5)
        with self.assertRaises(ValueError):
            trace.review(q, r, example(7)[2])
        with self.assertRaises(ValueError):
            trace.review(dict(q,reset='0'*64), r, bank)
        r['replay']['ticks'] -= 1
        with self.assertRaises(ValueError):
            trace.review(q, r, bank)

    def test_contact_order_and_depth(self):
        classify = trace.event_reader.classify
        self.assertEqual(classify([None]*3, '331'+'0'*277), 'no_confirmed_grasp')
        contact = '0'*4+'3'*8+'0'*268
        for stamps, depth in [([7,None,None],'grasp_only'),([7,8,None],'lift_only'),([7,8,11],'carry')]:
            self.assertEqual(classify(stamps,contact),depth)
        for stamps in ([7,None,11],[7,10,9],[7,8,13],[8,9,10],[None]*3):
            with self.assertRaises(ValueError):
                classify(stamps, contact)

    def test_stops_never_impute_b(self):
        q, r, bank = example(449)
        stop = trace.review(q,r,bank)
        self.assertEqual(stop,dict(index=449,action='stop',start='wrong_bin',stop_at=280,end=None))
        self.assertEqual(trace.summarize([stop])['complete']['n'],0)
        r['receipt']['outcome'] = example(5)[1]['receipt']['outcome']
        with self.assertRaises(ValueError):
            trace.review(q,r,bank)
        with self.assertRaises(ValueError):
            trace.summarize([dict(stop, end={})])

    def test_duplicate_and_missing_position(self):
        record = trace.review(*example(0))
        for seq in ([], [record,record], [dict(record,end=None)], [dict(record,action='unknown')]):
            with self.assertRaises(ValueError):
                trace.summarize(seq)

    def test_same_goal_different_starts_both_finish(self):
        wait, recovered, retained = (trace.review(*example(i)) for i in (0,5,7))
        self.assertEqual(wait['end']['stage'],'not_requested')
        self.assertTrue(recovered['end']['witnessed'])
        self.assertFalse(recovered['end']['wait_strict'])
        self.assertTrue(retained['end']['strict_only'])
        self.assertFalse(retained['end']['contact'])
        self.assertTrue(retained['end']['uninterrupted'])
        c = trace.summarize([wait,recovered,retained])
        self.assertEqual(c['retry']['matched']['strict'],dict(both=1,gain=1))
        self.assertEqual(c['recovered_with_carry'],1)
        self.assertEqual(c['retained_uninterrupted'],1)
        self.assertEqual(c['strict_without_witness']['n'],1)
        # Neither a favorable terminal label nor a change of state proves a repair on its own.
        recovered['start'] = 'unconfirmed'
        retained['end']['uninterrupted'] = False
        c = trace.summarize([recovered,retained])
        self.assertEqual(c['retained_without_confirmed_carry'],1)
        self.assertEqual(c['retained_uninterrupted'],0)
        self.assertEqual(c['recovered_with_carry'],0)

    def test_card_partition(self):
        card = trace.read(trace.HERE/'card.json')
        self.assertEqual(trace.pin(card),trace.CARD)
        self.assertEqual(sum(s['n'] for s in card['by_surface'].values()),640)
        total = card['all_positions']
        self.assertEqual(total['complete']['n']+total['stopped'],640)
        self.assertEqual(total['retry']['matched']['strict'],dict(gain=116,both=120,loss=9,neither=65))
        self.assertEqual(total['strict_without_witness']['counts']['contact'],0)
        self.assertEqual(total['retained_uninterrupted'],120)
        self.assertEqual(total['recovered_with_carry'],116)


if __name__=='__main__':
    unittest.main()
