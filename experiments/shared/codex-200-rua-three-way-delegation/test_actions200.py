from contextlib import redirect_stdout
from io import StringIO
import unittest

import actions200 as actions


class ActualAnswers(unittest.TestCase):
    def test_bound_question_set(self):
        a,b = actions.load()
        doc = actions.check()
        self.assertEqual(actions.sha(actions.encode(doc)),'bc5534592cc3964cf469bbadc8a3f87544af8ca267b65bbc3fdc5793f7613707')
        r = doc['actions']
        self.assertEqual((r['returns'],r['stable'],r['changed_by_rotation'],r['invalid']),(46,35,11,0))
        self.assertEqual((r['unique_gray'],r['questions'],r['unresolved']),(39,177,0))
        self.assertIsNone(r['physical_score'])
        self.assertEqual(r['by_menu']['hold_first']['gray'],{'HOLD':13})
        self.assertEqual(r['by_menu']['switch_first']['gray'],{'HOLD':11,'SWITCH':1,'SAME':1})
        self.assertEqual(r,actions.api.tally(actions.roster(),b['rows']+a['rows'],actions.exam.packet_pins(),three_way=True))

    def test_canonical_print(self):
        doc = actions.check()
        def render():
            with redirect_stdout(StringIO()) as out:
                actions.display(doc)
            return out.getvalue()
        expected = render()
        menus = doc['actions']['by_menu']
        menus['switch_first']['gray'] = dict(reversed(list(menus['switch_first']['gray'].items())))
        doc['actions']['by_menu'] = dict(reversed(list(menus.items())))
        self.assertEqual(render(),expected)

    def test_decisions_bound_to_worker(self):
        a,_ = actions.load()
        a['rows'][0]['answer'] = 'HOLD'
        self.assertRaises(ValueError,actions.exam.verify,'pilot',a)
