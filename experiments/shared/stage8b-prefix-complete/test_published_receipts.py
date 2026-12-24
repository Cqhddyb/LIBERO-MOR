"""End-to-end checks of the published summaries, not a new simulation."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_receipts as audit
import clean_only


class PublishedReceiptsTest(unittest.TestCase):
    def test_offline_reconstruction(self):
        def read(name, digest):
            return json.loads(audit.pinned(audit.HERE / name, digest))
        training = read('training_2026-12-24.json', '41fbdd6ee0d2c032b320a947e493a49f2538daeba195cbde4243a2b0b9eafab6')
        clean = read('clean_only.json', '1ba3a1a0cf1b0829ce321968562a7dcee8e92b820ac5954cce6d7fd8b545b442')
        replay = read('partial_replay.json', '9b11e4f99c6d7ddfef864bc6b286a2ac452b0bed86bc88734569df1e97cb2e9c')
        sensitivity = read('sensitivity.json', '83ed1dbddee606a63b9178927be759a6093ce74f6871030e2c94fe5da4a937c1')
        self.assertEqual(clean_only.summarize(clean['rows'], training, replay), clean['summary'])
        self.assertEqual(audit.rebuild(training, replay), sensitivity)
        self.assertIs(sensitivity['formal_complete'], False)
        self.assertIsNone(sensitivity['formal_gate'])
        self.assertTrue(all(d['clean_shortfall'] > 0 for d in clean['summary'].values()))
        self.assertEqual(sum(d['n'] for d in clean['summary'].values()), 740)
        measures = [p for r in replay['arms'].values() for p in r['probes'].values()]
        self.assertEqual(sum(p['observed'] for p in measures), 896)
        self.assertEqual(sum(p['frozen'] for p in measures), 1024)
        self.assertEqual(sum(p['withheld'] for p in measures), 128)
