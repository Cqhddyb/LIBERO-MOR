from copy import deepcopy
import unittest

import card164 as c
from card164 import cli, p, x


class Logs(unittest.TestCase):
    def test_gate(self):
        pilot=x.skill.read(p.HERE/'pilot.json')
        self.assertEqual(c.PILOT,x.pilots(pilot))
        for field in ('tokens','input_tokens','answer','packet'):
            bad=deepcopy(pilot)
            bad['8b']['calls'][0][field]=0
            with self.assertRaises(ValueError):
                x.pilots(bad)

    def test_controls(self):
        first=cli.score(cli.control('first'))['transfer']
        for mode in p.MODES:
            self.assertEqual(first[mode]['single']['n'],32)
            self.assertEqual(first[mode]['both_orders']['n'],0)
        bad=cli.control('abstain');bad['roster']='ef'*32
        with self.assertRaises(ValueError):
            cli.score(bad)

    def test_wrong_vocabulary_is_not_an_action(self):
        a,b=c.load()
        for m in x.MODELS:
            words,counts=c.breakdown(a[m]['rows']+b[m]['rows'])
            self.assertEqual(words['name']['A']+words['name']['B'],64 if m=='2b' else 61)
            self.assertEqual(words['button']['A']+words['button']['B'],64)
            if m=='8b':
                self.assertEqual([counts['button','release',i] for i in ('direct','delegate')],[0,15])
                self.assertEqual([counts['button','retain',i] for i in ('direct','delegate')],[16,16])

    def test_all(self):
        doc=c.check()
        for report in doc['results'].values():
            self.assertEqual((report['questions'],report['new_physical_trials']),(160,0))
            for split,n in [('dev',4),('transfer',16)]:
                panel=report[split]; pairs=panel['paired']
                self.assertEqual(sum(pairs[k] for k in ('both','button_only','name_only','neither')),4*n)
                self.assertEqual(pairs['legal_pairs']+pairs['any_invalid'],4*n)
                for mode in p.MODES:
                    info=panel[mode]
                    self.assertEqual(info['single']['n'],info['release_correct']+info['retain_correct'])
                    self.assertEqual(info['single']['n'],pairs['both']+pairs[mode+'_only'])
                    self.assertEqual(info['buttons']['INVALID'],info['release_invalid']+info['retain_invalid'])
                    self.assertEqual(info['direct']+info['delegate']+info['buttons']['INVALID'],4*n)
