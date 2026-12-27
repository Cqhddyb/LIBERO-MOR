from copy import deepcopy
import gzip
import json
import unittest

import card176 as c


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = json.loads(gzip.decompress((c.HERE/'episodes.json.gz').read_bytes()))

    def test_manifest_and_all_receipts(self):
        card = c.checked()
        self.assertEqual((card['registered'],card['calls'],card['unique_controls']),(80,320,40))
        for k,n in (('development',16),('transfer',64)):
            part = card[k]
            self.assertEqual((part['grants'],part['returned'],part['actionable_returns']),(3*n,3*n,2*n))
            self.assertEqual(part['clock']['sensor_captures'],8*n)
            self.assertEqual(part['clock']['control_sim_s'],14*n)
            self.assertEqual(part['clock']['model_calls'],4*n)
            self.assertEqual(part['release_prefixes'],n//2)
            self.assertEqual(part['update_pairs']['matched'],n//2)
            self.assertEqual(part['destination_reporting']['pairs'],n//2)
            self.assertEqual(part['fixed']['normal']['distinct_references'],n//2)
            self.assertEqual(sum(t['all']['requests'] for t in part['by_task'].values()),n)
            self.assertEqual(part['all']['reporting']['physical'],part['all']['strict'])

    def test_fake_handback_and_double_charging(self):
        r = self.ledger['records'][16]
        for mutate in ('grant','clock','camera','timer','policy','actuator'):
            x = deepcopy(r)
            if mutate=='grant':
                x['control']['grants'][1]['returned'] = False
            elif mutate=='clock':
                x['row']['online']['clock']['full']['complete_calls'] = 4
            elif mutate=='camera':
                x['row']['online']['decisions'][0]['rgb'][1] = '0'*64
            elif mutate=='policy':
                x['queries'][1]['reply']['choice'] = 'BASKET'
            elif mutate=='actuator':
                x['row']['physical']['changed'] = [221]
            else:
                x['wall_ns'] = round(x['row']['online']['clock']['full']['wall_s']*1e9)
            with self.assertRaises(ValueError):
                c.host.validate(16,x)

    def test_wrong_pilot_or_transfer_session(self):
        doc = deepcopy(self.ledger)
        doc['records'][16]['gate'] = doc['records'][4]['gate']
        with self.assertRaisesRegex(ValueError,'session mismatch'):
            c.validate(doc)
        doc['records'][0]['wall_ns'] += 1
        with self.assertRaisesRegex(ValueError,'development receipt'):
            c.validate(doc)

    def test_missing_trajectory_does_not_score(self):
        with self.assertRaisesRegex(ValueError,'incomplete panel'):
            c.summary(dict(self.ledger,records=self.ledger['records'][:-1]))
