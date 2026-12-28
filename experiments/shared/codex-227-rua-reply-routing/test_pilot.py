from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

import independent227
import route227 as r


class Pilot(unittest.TestCase):
    def test_original_questions(self):
        doc = r.check('development')
        self.assertEqual(r.digest(doc),r.PILOT)
        out = StringIO()
        with redirect_stdout(out):
            independent227.recount('development')
        self.assertEqual(out.getvalue().splitlines()[-1],r.PILOT)
        for group in doc['panels'].values():
            for stage in ('pick','place'):
                z = group['checks'][stage]
                self.assertEqual(z['identical_packets'],z['pairs'])
                self.assertEqual(z['changed_pairs'],0)
                self.assertEqual(z['wrong_slot_if_positional'],group['episodes'])

    def test_no_transfer_without_prior(self):
        with patch.object(r,'PILOT',None):
            self.assertRaises(ValueError,r.check,'transfer')
