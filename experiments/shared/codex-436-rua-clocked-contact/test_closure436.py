"""Reject attempts to turn missing technical evidence into valid contacts or a shorter batch."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import closure436 as c


class Incomplete(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = c.contact.catalog()
        cls.plan,cls.defs,_ = c.study.locked(cls.cat)

    def setUp(self):
        self.data = c.contact.ref.read(HERE/'transport.json.gz')
        self.batch = self.data['issued']

    def verify(self):
        return c.check(self.cat,self.plan,self.defs,self.data)

    def reject(self):
        with self.assertRaises(ValueError): self.verify()

    def test_unscored(self):
        card = self.verify()
        self.assertEqual(c.digest(card),'6590d402151e64de0962692c35b7f338c85d6f5342d81131ce494b530c17c14a')
        self.assertFalse(card['eligible_for_ranking'] or card['reissue_allowed'])
        self.assertIsNone(card['policy_score'])
        self.assertTrue(all(row['physical_score'] is None for row in card['rows']))
        self.assertEqual(card['rows'][-1]['observed_steps'],4)
        self.assertIsNone(card['rows'][-1]['verified_ticks'])
        self.assertIsNone(card['rows'][-1]['failed_channel'])

    def test_no_denominator_change(self):
        self.batch.pop()
        self.reject()

    def test_no_substitution(self):
        self.batch[-1] = self.batch[2]
        self.reject()

    def test_zero_is_not_unknown(self):
        self.batch[-1]['invalid'].update(observed=0,signals=0)
        self.reject()

    def test_no_speculative_cause(self):
        self.batch[-1]['invalid']['failed_channel']='wrist'
        self.reject()

    def test_no_alternate_error(self):
        self.batch[-1]['invalid']['error'] = '0'*64
        self.reject()

    def test_wrong_grant(self):
        self.batch[0]['trace']['grants'][1]['end']+=1
        self.reject()

    def test_missing_packet(self):
        self.batch[1]['received']['skill'].pop()
        self.reject()

    def test_no_score(self):
        self.batch[2]['physical_score']=0
        self.reject()

    def test_no_clock_reissue(self):
        self.assertNotEqual(self.plan['version'],self.plan['native']['protocol'])
        self.assertEqual(self.plan['native'],c.contact.freeze(self.cat,[c.study.TEST],**self.plan['native']['actor']))


if __name__=='__main__':
    unittest.main()
