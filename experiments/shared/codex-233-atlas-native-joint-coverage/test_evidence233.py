from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import audit233 as audit
from audit233 import cli


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = cli.source()
        cls.cases = cli.catalog.catalog()[1]

    def test_old_witnesses_not_native(self):
        for part in ('pilot','full'):
            with self.assertRaisesRegex(ValueError, 'different reset'):
                cli.join(self.inputs, self.cases, part)
            doc = audit.verify(part)
            self.assertFalse(doc['exact_gate_passed'])
            for key in ('whole_catalog_score','exact_witness_score','shared_score'):
                self.assertIsNone(doc[key])

    def test_mismatched_native_observation_blocks_both(self):
        for k in ('rgb','trace','end'):
            data = deepcopy(self.inputs)
            r = data['panels']['molmo']['first']['rows'][0]
            if k == 'rgb':
                r['rgb']['agentview'] = 'a'*64
            else:
                r[k] = 'f'*64
            with self.assertRaisesRegex(ValueError, 'different native'):
                cli.join(data,self.cases,'pilot',native_only=True)

    def test_duplicate_source(self):
        data = deepcopy(self.inputs)
        rows = data['panels']['molmo']['next']['rows']
        rows[1] = rows[0]
        with self.assertRaisesRegex(ValueError,'duplicate native'):
            cli.select(data,'full')

    def test_coverage_partitions(self):
        report, rows = cli.published('full')
        self.assertEqual(len(rows),680)
        self.assertEqual(report['coverage']['model_requests'],836)
        self.assertEqual(report['native_only']['population']['semantics'],180)
        self.assertEqual(report['coverage']['trace_end_on_verified'],{'00':330,'01':0,'10':0,'11':94})
        self.assertEqual(report['coverage']['verified']['both']['requests'],412)
        for r in rows:
            for v in r['results'].values():
                self.assertEqual(v['status']=='complete_panel', v['events'] is not None)
                self.assertEqual(v['status'] in ('complete_panel','partial_panel_receipt'), v['replay'] is not None)

    def test_export_readback(self):
        with TemporaryDirectory() as td:
            dest = Path(td)/'copy'
            cli.export(dest, 'pilot')
            audit.verify('pilot', folder=dest)
            with self.assertRaises(FileExistsError):
                cli.export(dest, 'pilot')
            (dest/'requests.json').write_bytes(b'[]')
            with self.assertRaisesRegex(ValueError,'unexpected export'):
                audit.verify('pilot', folder=dest)
