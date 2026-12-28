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
