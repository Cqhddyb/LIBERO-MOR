from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import resume201 as resume
from resume201 import p, read, save, ticket


class Withdrawal(unittest.TestCase):
    def test_failed_gate_not_converted_to_a_failure_or_a_pass(self):
        docs,fresh = resume.cut(1)
        self.assertEqual(len(docs),1)
        self.assertEqual(fresh,p.slots(1)[2:])
        self.assertEqual(len(fresh),12)
        self.assertRaises(ValueError,p.check,4,docs[0])
        self.assertRaises(ValueError,resume.cut,-1)
        with patch.object(resume,'part',return_value=[dict(docs[0],exclusive_at_end=True)]):
            self.assertRaises(ValueError,resume.cut,1)

    def test_new_session_cannot_reopen_a_ticket(self):
        rows = read(p.HERE/'pilot.json')
        with TemporaryDirectory() as tmp, patch.object(resume.run,'inspect',side_effect=lambda _,i: rows[i]), \
             patch.object(resume,'verify_prior') as prior:
            root = Path(tmp)
            pilot = root/'session--1'
            pilot.mkdir()
            save(pilot/'complete.json',resume.PILOT)
            save(pilot/'receipts.json',rows)
            original = root/'session-1'
            original.mkdir()
            save(original/'assigned.json',dict(roster=resume.run.PLAN,slots=p.slots(1)))
            self.assertEqual(resume.authorize(root,1),p.slots(1)[2:])
            prior.assert_called_once_with(root,4,resume.cut(1)[0][0])
            # Even an empty reservation is enough to block, including on the paired side.
            for i in (5,22):
                d = root/ticket(i)['key']
                d.mkdir()
                self.assertRaises(ValueError,resume.authorize,root,1)
                d.rmdir()
            (root/'tail-1').mkdir()
            self.assertRaises(ValueError,resume.authorize,root,1)
