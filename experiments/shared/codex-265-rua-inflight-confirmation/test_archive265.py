import unittest

import card265 as c
import run265 as r


class Physical(unittest.TestCase):
    def test_cross_reader_and_denom(self):
        card = c.verify()
        for name,ref,pilot in [('pilot',c.PILOT,True),('complete',c.COMPLETE,False)]:
            raw = c.audit.read(name+'.json',ref)
            out = r.check(raw,pilot)
            self.assertEqual(out['trials'],14 if pilot else 56)
        self.assertEqual((card['physical_ticks'],card['reference_ticks'],card['matched_writer_paths']),(632,80,28))
        self.assertEqual(card['policy_calls'],0)
        self.assertIsNone(card['task_score'])

    def test_intervals_and_execution(self):
        report = c.verify()['by_writer']
        self.assertEqual(report['direct'],report['skill'])
        counts = report['direct']
        self.assertEqual((counts['confirmed_middle'],counts['applied_middle'],counts['entered_middle']),(128,140,152))
        self.assertEqual(counts['positive_joint_delta'],counts['same_host_different_execution'])
        self.assertEqual(counts['outer_receipts_resolved'],4)

    def test_misreported_actual_as_confirmed(self):
        d = c.audit.read('complete.json',c.COMPLETE)
        t = d['surfaces'][-1]['trials'][11]
        self.assertEqual((t['host']['confirmed_final'],t['witness']['ticks']),(15,16))
        t['host']['receipt']['executed']=12
        self.assertRaises(ValueError,r.check,d,False)
        self.assertRaises(ValueError,c.audit.recount,d)


if __name__=='__main__':
    unittest.main()
