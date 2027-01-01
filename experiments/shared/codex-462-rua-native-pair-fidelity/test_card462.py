"""Public, read-only checks. No image or action tape, model, renderer or GPU."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import card462 as card
import vla_diag_rua as app


class Recount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary,cls.raw = card.example()

    def test_three_routes_do_not_multiply_source_ticks(self):
        c = self.summary
        self.assertEqual(c['source_ticks'],1120)
        self.assertIsNone(c['success'])
        self.assertIsNone(c['pace'])
        self.assertFalse(c['autonomous'])
        self.assertEqual(c['nonternary_grip_ticks'],0)
        for name,r in c['routes'].items():
            self.assertEqual(r['captures'],280)
            self.assertEqual(r['requests'],r['captures']+r['hits'])
            self.assertEqual(r['direct_ticks']+r['skill_ticks'],1120)
            self.assertEqual(r['terminal']+r['redelegated']+r['next_direct'],r['returns'])
        self.assertEqual(c['routes']['delegate']['next_direct'],0)
        self.assertEqual(c['routes']['alternate']['next_direct'],70)

    def test_reject_lost_budget_or_continuation(self):
        original = self.raw['rows'][0]['routes']['delegate']
        for k,field,v in [('writes','start',0),('writes','writer','direct'),('grants','physical_can_act',True),
                          ('grants','returned',1),('summary','terminal',0)]:
            bad = deepcopy(original)
            target = bad[k] if k=='summary' else bad[k][-1]
            target[field] = v
            self.assertRaises(ValueError,card.tally,'delegate',bad,original['summary']['commands'])

    def test_readonly_export(self):
        with TemporaryDirectory() as folder,patch.object(card,'example',return_value=(self.summary,self.raw)):
            dest = Path(folder)/'report.json'
            args = ['example','fidelity','--out',str(dest)]
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                app.main(args)
            self.assertEqual(json.loads(buffer.getvalue()),self.summary)
            self.assertEqual(card.pin(card.load(dest.read_bytes())),card.REPORT)
            self.assertRaises(FileExistsError,app.main,args)
            self.assertRaises(ValueError,app.main,args+['--pairs-zip','wrong.zip'])
            self.assertNotIn('fidelity',app.CLI_HOSTS)


if __name__=='__main__':
    unittest.main()
