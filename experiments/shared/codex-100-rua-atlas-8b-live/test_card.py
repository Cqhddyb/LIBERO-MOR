from copy import deepcopy
import gzip
import json
import unittest
import card as c


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = json.loads(gzip.decompress((c.HERE/'development.json.gz').read_bytes()))

    def test_first_layout(self):
        rows=c.verify('development',self.panel)
        self.assertEqual(c.clocks(self.panel['records'])['control_steps'],2240)
        self.assertEqual(c.clocks(self.panel['records'])['model_calls'],32)
        self.assertEqual(c.group(rows)['release_pairs']['pairs'],4)
        self.assertIsNone(c.rate(0,0)['rate'])

    def test_negative_controls(self):
        for key in ('clock','tokens','label','repeat','replay','order','missing'):
            doc=deepcopy(self.panel)
            r=doc['records'][0]
            if key=='clock': r['trace']['timing']['simulation_steps']-=1
            if key=='tokens': r['queries'][0]['input_tokens']+=1
            if key=='label': r['trace']['declaration']='done' if r['trace']['declaration']=='give_up' else 'give_up'
            if key=='repeat': r['row']['online']['decisions'][0]['reused']=True
            if key=='replay': r['row']['replay']='0'*64
            if key=='order': doc['records'].reverse()
            if key=='missing': doc['records'].pop()
            with self.subTest(tamper=key),self.assertRaises(ValueError):
                c.verify('development',doc)

    def test_frozen_roster_and_published_card(self):
        report = c.build(list(c.PANELS))
        self.assertEqual(report, json.loads((c.HERE/'card.json').read_bytes()))
        p = report['panels']['combined']
        self.assertEqual((p['cost_8b']['model_calls'],p['cost_8b']['control_steps'],p['cost_8b']['replay_count']),
                         (160,11200,40))
        for key in ('reference_2b', 'online_8b'):
            g = p[key]
            eligible = g['correctly_routed_release_pairs']
            self.assertEqual(eligible['eligible']['n'] + sum(eligible['excluded'].values()), 20)
            for arm in ('normal','fault'):
                self.assertEqual(g[arm]['strict']['d'], 20)
                z = g[arm]['declaration']
                self.assertEqual(z['done']+z['failed']+z['invalid'], 20)
                self.assertEqual(z['done_and_strict']['n']+z['false_done_among_done']['n'], z['done'])
                self.assertEqual(sum(p['paired_strict'][arm].values()),20)
        self.assertFalse(report['pace'] or report['official_aspire'])
