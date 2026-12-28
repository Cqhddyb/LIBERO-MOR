import copy
import unittest
import review218 as a


class Bound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = a.read(a.HERE/'live-pilot.json.gz',a.PILOT)

    def test_result(self):
        result = a.card([self.batch],True)
        self.assertEqual(a.pin(result),'183a0c9c659b0d827a44133c534ac2f81b4b8837c6eaa131901be41ffe417070')
        self.assertEqual(result['overall']['correct'],8)
        self.assertEqual(result['crossed']['goals']['correct'],0)
        self.assertEqual(result['crossed']['active_skill']['correct'],0)

    def test_complete(self):
        result = a.verify()
        self.assertEqual(a.pin(result),'e90b41fafa9a84dc81640cea7f422cdc3a252b4763fb5963c894c9549efa9729')
        self.assertEqual(result['crossed']['goals']['opportunity_n'],48)
        self.assertEqual(result['crossed']['active_skill']['opportunity_n'],40)
        self.assertEqual(result['overall']['selection_missed'],12)
        self.assertEqual(result['overall']['right_but_failed'],48)

    def test_diagnostic_gap_is_not_a_terminal_failure(self):
        refs,card = a.references()
        passes = [r for r in card['rows'] if r['keep']]
        rows = [refs[r['start']]['arms'][2*r['goal']]['motion']['signals'] for r in passes]
        # Support is mandatory for the final 20 ticks, not every prior tick.
        self.assertEqual(len(rows),16)
        self.assertTrue(all(all(x[14] & (1<<(r['goal']//2)) for x in s[-20:]) for s,r in zip(rows,passes)))
        self.assertEqual(sum(any(not any(x[14] & (1<<(r['goal']//2)) for x in s[j:j+3])
                                 for j in range(278)) for s,r in zip(rows,passes)),7)

    def test_ledgers(self):
        for k,v in [('motion','a'*64),('reset','b'*64),('sim_us',13000000)]:
            with self.subTest(key=k),self.assertRaises(ValueError):
                a.validate(a.locked()['pilot'][0],dict(self.batch['rows'][0],**{k:v}))

    def test_handoff(self):
        for k,v in [('branch','flush'),('answer','WITHDRAW'),('spent_rejected',1),('wall_ns',a.api.WALL),
                    ('sensor_ns',0),('hits',1),('wait_ns',1),('question','f'*64),('requested','b'*64)]:
            row = copy.deepcopy(self.batch['rows'][0])
            row['host'][k] = v
            with self.subTest(key=k),self.assertRaises(ValueError):
                a.validate(a.locked()['pilot'][0],row)

    def test_missing_or_swapped(self):
        arr = self.batch['rows']
        for rows in [arr[:-1],arr[::-1],[arr[0]]+arr[:-1]]:
            with self.assertRaises(ValueError):
                a.card([dict(self.batch,rows=rows)],True)

    def test_calibration(self):
        gate = copy.deepcopy(self.batch['gate'])
        gate['checks'][1]['response'] = '0'*64
        with self.assertRaises(ValueError):
            a.gate(gate)


if __name__=='__main__':
    unittest.main()
