import copy
import unittest

import card220 as c
import independent220 as audit


class Evidence(unittest.TestCase):
    def test_independent(self):
        doc = c.check()
        self.assertEqual(c.pin(doc),'ae32528e494889d1fc26085b822530744830e56afeaed40601e97cb3dcd9be77')
        self.assertEqual((doc['new_calls'],doc['archive_2b'],doc['synthetic'],doc['new_physical']),(255,128,20,0))
        for m,other in audit.audit().items():
            card = doc['cards'][m]
            self.assertEqual(card['decisions']['correct'],other['actions']['correct'])
            for w in c.worker.ACTS:
                self.assertEqual(card['decisions']['choices'][w],other['actions'].get(w,0))
            for k in ('per_prefix','paired','mirrored'):
                actual,second = card[k]['all'],other[k]
                self.assertEqual(actual['reports'],second['reports'])
                self.assertEqual(actual['actions_bounds'],[second['min_actions'],second['max_actions']])
                for cell in ('both','report_only','actions_only','neither'):
                    self.assertEqual(card['common'][k]['all'][cell],second.get(cell,0))
                for sub in card[k].values():
                    self.assertEqual(sub['planned'],sub['n']+sub['incomplete'])
                    self.assertEqual(sub['n'],sum(sub[x] for x in ('both','report_only','actions_only','neither')))

    def test_missing_is_not_wrong(self):
        gap = c.interruption()['stopped8']['reservation']['question']
        ideal = {key:(c.worker.NAMES[q['pair']%4//2] if q['kind']==-1 else c.bank.panel.intent(q['pair']%4,q['kind']))
                 for key,q in c.schedule()[1].items()}
        with self.assertRaises(ValueError):
            c.summarize(ideal,gap)
        del ideal[gap]
        partial = c.summarize(ideal,gap)
        self.assertEqual(partial['decisions']['correct_bounds'],[127,128])
        self.assertEqual(partial['decisions']['choices']['INVALID'],0)
        self.assertEqual(partial['paired']['all']['both_bounds'],[31,32])
        self.assertEqual(partial['paired']['all']['both'],31)
        ideal[gap] = 'INVALID'
        bad = c.summarize(ideal)
        self.assertEqual(bad['paired']['all']['both_bounds'],[31,31])
        self.assertEqual(bad['decisions']['choices']['INVALID'],1)
        ideal[gap] = None
        with self.assertRaises(ValueError):
            c.summarize(ideal)

    def test_no_second_gap(self):
        data = c.read(c.HERE/'rest.json',c.REST)
        for m in c.MODELS:
            sample = copy.deepcopy(data[m])
            sample['calls'].pop()
            sample['rows'].pop()
            with self.assertRaises(ValueError):
                c.verify(m,'rest',sample)


if __name__=='__main__':
    unittest.main()
