from copy import deepcopy
import unittest

import card197 as c


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = c.read(c.HERE/'pilot.json')

    def test_no_aggregate_before_all_arms(self):
        doc,data = c.collect({-1:self.first})
        self.assertEqual((doc['new_physical'],doc['reused'],len(doc['pending'])),(4,2,90))
        self.assertIsNone(doc['scores'])
        self.assertIsNone(data)
        self.assertRaises(ValueError,c.collect,{-1:self.first,0:self.first})
        self.assertRaises(ValueError,c.collect,{-1:self.first[::-1]})

    def test_do_not_borrow_dual_strict(self):
        for i,j in ((50,15),(90,19)):
            d = c.p.existing()[j]
            row,flags = c.pack(i,d)
            self.assertEqual(row['window'],'3'*10)
            self.assertEqual(flags['strict'],not row['contact'])
            self.assertFalse(d['physical']['process']['terminal']['strict'])
            self.assertRaises(ValueError,c.pack,i,self.first[0])

    def test_frozen_mapping_including_false_rejects(self):
        groups,menus = c.groups(),c.choices()
        self.assertEqual((len(groups['matched_origin']),len(groups['all'])),(32,48))
        for key,g,b in [('accept_first',9,2),('reject_first',5,1)]:
            self.assertEqual(sum(menus[key][x]=='hold' for x in groups['positive']),g)
            self.assertEqual(sum(menus[key][x]=='hold' for x in groups['negative']),b)

    def test_handover_clock_and_query(self):
        for field in ('frame','commands','image','time','parent','contact'):
            r = deepcopy(self.first[1])
            if field=='frame': r['wire']['queries'][0]['frame'] = 270
            if field=='commands': r['wire']['queries'][1]['applied'] = '0'*64
            if field=='image': r['rgb'].reverse()
            if field=='time': r['clock']['full']['complete_calls'] = 0
            if field=='parent': r['prefix']['states'] = 'f'*64
            if field=='contact':
                r['physical']['process']['terminal']['terminal_contact_steps'] = {'unseen':1}
                r['replay'] = c.sha(c.encode(r['physical']))
            with self.subTest(field=field),self.assertRaises(ValueError):
                c.pack(1,r)
