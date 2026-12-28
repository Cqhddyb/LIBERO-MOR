from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

import cross228 as c
import independent228


class Transfer(unittest.TestCase):
    def test_transfer_and_portable(self):
        out = StringIO()
        with redirect_stdout(out):
            independent228.recount('transfer')
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)/'pairs'
            doc = c.check('transfer',out=dest)
            self.assertEqual(c.digest(doc),out.getvalue().splitlines()[-1])
            for name,counts in [('living',(15,10,5,120)),('tray',(45,28,17,340))]:
                z = doc['panels'][name]
                data = c.read(dest/(name+'.json'))
                self.assertEqual(c.digest(data),z['projection'])
                self.assertEqual(c.score(data),z['result'])
                cli = c.HERE.parents[2]/'scripts'/'vla_diag_rua_crossed.py'
                raw = subprocess.check_output([sys.executable,'-I','-S','-B',str(cli),str(dest/(name+'.json'))],cwd=folder)
                self.assertEqual(json.loads(raw),z['result'])
                both = z['result']['scheduled']
                event = both['all']['strict']
                self.assertEqual((event['bound'],event['crossed'],event['loss'],z['direct_ticks']['bound']),counts)
                self.assertEqual(event['gain'],0)
                self.assertEqual(both['interrupted']['strict']['loss'],counts[2])
                self.assertEqual(z['direct_ticks']['bound'],z['direct_ticks']['crossed'])
                self.assertEqual(both['both_strict']['crossed'],0)

    def test_compatible_179_export(self):
        # A separate third-party input format should not be necessary.
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)/'legacy'
            c.tray.recount(folder=dest)
            for split in ('development','transfer'):
                result = c.score(c.read(dest/(split+'.json')))
                self.assertEqual(result,c.read(c.HERE/(split+'.json'))['panels']['tray']['result'])
