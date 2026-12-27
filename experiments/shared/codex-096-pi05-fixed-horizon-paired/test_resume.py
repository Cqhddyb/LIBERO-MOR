import gzip
import json
from pathlib import Path
import tempfile
import unittest

import fixed_plan as p
import fixed_rollout as r


class ResumeTest(unittest.TestCase):
    def test_prior_trace_must_be_complete_and_bound_to_shard(self):
        doc, _ = p.load()
        row = doc['rows'][0]
        suite = row['suite']
        rt = dict(suite=suite, checkpoint_digest=p.CHECKPOINT, openpi_revision=p.OPENPI,
                  plan_sha256=p.digest(doc))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'runtime.json').write_text(json.dumps(rt))
            (root/'bad.partial').write_bytes(b'incomplete')
            self.assertEqual(r.completed(root, doc, suite), set())
            trace = dict(row=row, runtime_sha256=p.digest(rt), plan_sha256=p.digest(doc),
                         frames=[{'step':t} for t in range(row['horizon'])])
            out = root / (row['id'] + '.json.gz')
            out.write_bytes(gzip.compress(r.encode(trace)))
            self.assertEqual(r.completed(root, doc, suite), {row['id']})
            with self.assertRaises(ValueError):
                r.completed(root, doc, 'libero_object')
            trace['frames'].pop()
            out.write_bytes(gzip.compress(r.encode(trace)))
            with self.assertRaises(ValueError):
                r.completed(root, doc, suite)
