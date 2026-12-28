import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import card238 as c
import independent238
from test_gripper import captures
from run238 import codec, validate


class TestReceipts(unittest.TestCase):
    def test_no_late_as_failure(self):
        sample = dict(strict_first=260,strict=True,followed=True,strict20=False)
        late = dict(sample,strict_first=261,followed=False,strict20=None)
        never = dict(late,strict_first=None,strict=False)
        self.assertEqual(c.window([sample,late,never]),dict(strict20=0,followed=1,late=1,never=1))
        self.assertRaises(ValueError,c.first,dict(late,strict20=False))
        self.assertRaises(ValueError,c.first,dict(never,strict=True))

    def test_no_rescoring_after_reassignment(self):
        rows = c.skill.read(c.HERE/'pilot.json')
        rest = json.loads(gzip.decompress((c.HERE/'rest.json.gz').read_bytes()))
        self.assertRaises(ValueError,c.audit,rows,rest[:-1])
        self.assertRaises(ValueError,c.audit,rows,rest[::-1])
        self.assertRaises(ValueError,validate,3,rows[0])
        row = rest[1][1]
        i = row['ticket']['index']
        row['physical']['prefixes']['240'][1] = '0'*64
        row['replay'] = c.pin(row['physical'])
        self.assertRaises(ValueError,validate,i,row)

    def test_independent(self):
        self.assertEqual(independent238.recount(),c.pin(c.check()))

    def test_disconnected_cli(self):
        cmd = [sys.executable,'-B','-I','-S',codec.__file__]
        self.assertEqual(json.loads(subprocess.check_output(cmd))['requests'],codec.probes())
        doc = dict(schema=codec.VERSION,direct=captures('closure'),skill=captures('signed_close'))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'sample.json'
            for i in (0,1):
                if i:
                    doc['direct']['backend'][0][-1] = 0
                path.write_text(json.dumps(doc),encoding='utf8')
                run = subprocess.run(cmd+['--measurements',path],capture_output=True,timeout=15)
                self.assertEqual(run.returncode,i)
                self.assertIs(json.loads(run.stdout)['passed'],not i)


if __name__=='__main__':
    unittest.main()
