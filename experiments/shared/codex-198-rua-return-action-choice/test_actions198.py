from contextlib import redirect_stdout
from io import StringIO
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import actions198 as c
from actions198 import api, exam


class ReplyEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        a,b = c.load()
        cls.rows = a['rows']+b['rows']
        cls.manifest = c.reference.manifest()

    def test_decision_totals_before_physics(self):
        doc = c.check()
        self.assertEqual(c.sha(c.encode(doc)),'6324240a05229c12ce2935508d2fb1091735e4b89f4b0cbe471d89c705432516')
        x = doc['actions']
        self.assertEqual((x['stable'],x['switched'],x['invalid'],x['unique_gray']),(38,10,0,26))
        self.assertEqual(x['by_menu']['hold_first']['gray'],{'HOLD':13})
        self.assertEqual(x['by_menu']['retry_first']['gray'],{'HOLD':3,'RETRY':10})
        self.assertIsNone(x['physical_score'])
        self.assertEqual(api.tally(self.manifest,self.rows[::-1],exam.packet_pins()),x)

    def test_menu_and_gray_display_are_order_independent(self):
        doc = c.check()
        def render():
            with redirect_stdout(StringIO()) as buf:
                c.display(doc)
            return buf.getvalue()
        expected = render()
        menus = doc['actions']['by_menu']
        menus['retry_first']['gray'] = dict(reversed(list(menus['retry_first']['gray'].items())))
        doc['actions']['by_menu'] = dict(reversed(list(menus.items())))
        self.assertEqual(expected,render())

    def test_unresolved_real_reply_blocks_that_menu_only(self):
        rows = deepcopy(self.rows)
        _,_,cells = api.register(self.manifest)
        k = cells[0]['positive',0]
        next(r for r in rows if r['question']==k)['answer'] = 'INVALID'
        data = api.tally(self.manifest,rows,exam.packet_pins())
        self.assertEqual(data['unresolved'],1)
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/'out'
            api.export_choices(data,out)
            self.assertFalse((out/'hold_first.json').exists())
            self.assertTrue((out/'retry_first.json').is_file())

    def test_reject_bad_binding(self):
        self.assertRaises(ValueError,api.tally,self.manifest,self.rows[1:],exam.packet_pins())
        for d in (dict(answer='ACCEPT'),dict(packet='2'*64),dict(question=self.rows[1]['question'])):
            rows = deepcopy(self.rows)
            rows[0].update(d)
            self.assertRaises(ValueError,api.tally,self.manifest,rows,exam.packet_pins())
