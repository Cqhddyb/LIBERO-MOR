import unittest

import card175 as c
from vla_diag_rua_skill_coverage import coverage


class Recount(unittest.TestCase):
    def test_unknown_not_failure(self):
        card = coverage('abcd',[('a','primary',True),('b','added',None),('c','blocked',None),('d','added',False)])
        p = card['augmented']
        self.assertEqual((p['unavailable'],p['unverified'],p['failed'],p['verified']),(1,1,1,2))
        self.assertEqual(p['strict_among_verified']['rate'],.5)
        self.assertEqual(p['verified_coverage']['rate'],.25)
        self.assertIsNone(coverage('x',[('x','blocked',None)])['primary']['strict_among_verified']['rate'])

    def test_bad_evidence(self):
        for rows in ([],[('x','blocked',False)],[('x','primary',1)],[('y','primary',True)],
                     [('x','primary',True),('x','added',True)]):
            with self.assertRaises(ValueError):
                coverage('x',rows)

    def test_dev(self):
        rows = c.read(c.HERE/'dev_controls.json',c.DEV_CONTROLS)
        doc = c.panel('dev',c.motion.development(),rows)
        self.assertEqual(doc['all']['returns']['n'],24)
        self.assertEqual(doc['all']['actionable'],16)
        self.assertEqual(doc['all']['routes']['primary']['unavailable'],4)
        self.assertEqual(doc['all']['routes']['added_strict']['n'],4)
        self.assertEqual(doc['paired']['matched'],4)
