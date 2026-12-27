from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

import inputs177 as src
from inputs177 import p


class Panel(unittest.TestCase):
    def test_historical_proofs(self):
        spec,pin = src.roster()
        self.assertEqual(pin,src.PANEL)
        tasks = p.components.index(spec,pin)
        self.assertEqual(len(tasks),456)
        self.assertEqual(sum(x['profile']==p.RESPONSE for _,_,x in tasks.values()),440)
        self.assertTrue(all(x['profile']==p.RESPONSE for t,_,x in tasks.values() if t.goal in p.GOALS))
        self.assertEqual(len(set(tasks)&src.archive.single_rows().keys()),32)

    def test_rgb_and_reset_are_not_optional(self):
        plan,pairs,_ = p.locked()
        jobs = p.gate.locked()[0]['jobs']
        k = next(i for i in pairs if jobs[i]['reuse'])
        legacy = src.archive.census.controls(plan['identity'])
        witness = p.evidence(pairs[k],p.RESPONSE)
        for name in ('trace','handover','rgb'):
            with self.assertRaises(ValueError):
                src.history(jobs[k],dict(witness,**{name:None}),legacy)
        with self.assertRaises(ValueError):
            src.history(jobs[k],witness,{})

    def test_pilot_plus_old_never_yields_scores(self):
        pilot = src.read(p.HERE/'pilot.json')
        status,rows = src.inventory({-1:pilot})
        self.assertEqual(status['pending'],list(range(6,424)))
        self.assertFalse(status['complete'])
        (_,_,data),scores = src.inputs(rows)
        self.assertIsNone(scores)
        self.assertEqual(len(data['rows']),38)
        for bad in ({},{-1:pilot[::-1]},{-1:pilot,0:pilot}):
            with self.assertRaises(ValueError):
                src.inventory(bad)

    def test_unknown_shard(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            (root/'pilot.json').write_bytes((p.HERE/'pilot.json').read_bytes())
            (root/'shard8.json.gz').touch()
            with self.assertRaises(ValueError):
                src.load(root)
