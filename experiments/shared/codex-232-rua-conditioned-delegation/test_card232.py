from copy import deepcopy
import unittest

import card232 as report
from exam232 import HERE, read, verify
import independent232


class Published(unittest.TestCase):
    def test_public_panels(self):
        card = report.check()
        self.assertEqual((card['starts'],card['returns'],card['new_physical_runs']), (22,46,0))
        self.assertIsNone(card['full_48_score'])
        for g,n in [('all',46), ('matched_origin',32)]:
            for menu, doc in card['panels'][g].items():
                self.assertEqual(doc['paired']['returns'], n)
                for a in report.AGENTS:
                    self.assertEqual(doc[a]['overall']['strict'], doc[a]['overall']['supported'])
                    self.assertEqual(sum(doc[a]['overall']['strict']['allocation'].values()), n)
        self.assertEqual(independent232.audit(), 72)

    def test_changed_reply_or_wire(self):
        raw = read(HERE / 'pilot.json')
        verify('pilot', raw)
        for key,v in [('answer','INVALID'), ('packet','0'*64), ('wait_ns',False)]:
            doc = deepcopy(raw)
            doc['rows'][0][key] = v
            with self.assertRaises(ValueError):
                verify('pilot', doc)

    def test_no_subset_projection_of_invalid_menu(self):
        out = {'x':{'source':'a'}, 'y':{'source':'b'}}
        maps = {a:{s:{'x':'same', 'y':'same', 'other':'invalid'} for s in report.MENUS}
                for a in report.AGENTS}
        d = report.compare(out, maps)
        for r in d.values():
            self.assertEqual(r, {'2b':None, '8b':None, 'paired':None})

    def test_one_sided_errors(self):
        r = dict(source='a', a=dict(strict=True, supported=False), b=dict(strict=False, supported=False))
        got = report.contrast({'q':r}, {'2b':{'q':'same'}, '8b':{'q':'switch'}})
        self.assertEqual(got['strict']['only_2b'], 1)
        self.assertEqual(got['supported']['changed_choice_only'], 1)
        with self.assertRaises(ValueError):
            report.contrast({'q':r}, {'2b':{'q':'switch'}, '8b':{'z':'same'}})
