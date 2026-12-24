from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import motion_projection as mp
import motion_witness as witness
from test_attempts import trace
from test_sensors import grid
from vla_diag_attempts import attempt_report


def record(seq, *, horizon=30, slip=None):
    score = dict(strict_first=None, strict=False, c3b_trigger_step=slip)
    return {0:(horizon,1,[[1,seq]],score)}


def control():
    card, rows = grid()
    base = mp.base.pack(card,rows)
    events = [None]*560
    for packed, row in zip(base['rows'],rows,strict=True):
        slip = row['probe_events'].get('c3b_trigger_step')
        single = trace([3]*4+[1]+[3]*4+[0]*3, (4,9) if packed[0]%2 else (4,), slip=slip)
        targets = [single]+[trace([0]*12) for _ in row['primary_targets'][1:]]
        row['motion'] = dict(targets=targets)
        events[packed[0]] = mp.compact(row['motion'])
    doc = dict(base=base,fields=mp.FIELDS,schema=mp.SCHEMA,events=events,private_trace_commitment='0'*64,
               events_sha256=mp.sha(['0'*64,base['card_sha256'],events]))
    return doc, attempt_report(card,rows)


class MotionWitness(unittest.TestCase):
    def test_both_recorded_examples(self):
        card,rows = mp.verified(HERE/'motion_smoke')
        measured = attempt_report(card,rows)['by_probe']
        for row in rows:
            data = mp.compact(row['motion'])
            items = {0:(row['score']['horizon'], len(row['primary_targets']),data,row['score'])}
            self.assertEqual(witness.count(row['probe'],items),measured[row['probe']])

    def test_full_grid_reordered_rows_and_broken_evidence(self):
        doc, report = control()
        self.assertEqual(witness.check(doc,report),mp.sha(report))
        for bad in ('missing','target','time','aggregate'):
            d, r = deepcopy(doc), deepcopy(report)
            if bad=='missing': d['events'].pop()
            if bad=='target': d['events'][0].append([None,[]])
            if bad=='time': d['events'][0][0][1][0][2] = 3
            if bad=='aggregate': r['by_probe']['s0']['targets']['transported'] += 1
            d['events_sha256'] = mp.sha([d['private_trace_commitment'],d['base']['card_sha256'],d['events']])
            with self.assertRaises(ValueError,msg=bad):
                witness.check(d,r)

    def test_forced_window_edges_and_replacement(self):
        # Open on ticks 9..23. Stop at clear inclusive, or before the next stable grasp.
        for start, stop, expected in [(3,8,False),(3,9,True),(23,29,True),(24,29,False)]:
            entry = [start,start,start+1,stop-2,stop,False,expected,False]
            out = witness.count(witness.SLIP,record([entry],slip=8))['carried_attempts']
            self.assertEqual(out['forced_overlap']['n'],int(expected))
            entry[6] = not expected
            with self.assertRaisesRegex(ValueError,'forced window'):
                witness.count(witness.SLIP,record([entry],slip=8))
        steps = [[3,3,4,5,None,None,False,False],[9,9,10,11,13,False,True,False]]
        out = witness.count(witness.SLIP,record(steps,slip=8))
        self.assertEqual(out['targets']['path_only_on_later_carry'],1)
        self.assertEqual(out['carried_attempts']['no_forced_overlap']['endings']['regrasp_before_clear3'],1)

    def test_endings_and_censoring(self):
        episodes = {}
        for i,(end,shift) in enumerate([(None,False),(None,True),(29,False),(28,False)]):
            episodes[i] = record([[3,3,4,end,None,None,False,shift]])[0]
        result = witness.count('C3a_displacement',episodes)
        bins = result['carried_attempts']['all']['endings']
        self.assertEqual([bins[k] for k in ('held_to_horizon','shift_censored','short_followup','other_no_clear3')],
                         [1,1,1,1])
        with self.assertRaisesRegex(ValueError,'intervention'):
            witness.count('s0',episodes)
        with self.assertRaisesRegex(ValueError,'repeated'):
            witness.count('C3a_displacement',record([[3,3,4,None,None,None,False,True],
                                                     [12,13,14,None,None,None,False,True]]))
