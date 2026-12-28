from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import card226 as c
import independent226 as independent


class Recount(unittest.TestCase):
    def test_archives_and_denominators(self):
        vals = independent.verify(True)
        card = c.check()
        self.assertEqual(vals['verdicts'],card['verdicts'])
        summary = card['summary']
        self.assertEqual(summary['graphs'],dict(both=53,one=6,neither=1))
        self.assertEqual((summary['balanced_requests'],summary['balanced_semantics']),(106,82))
        self.assertEqual((summary['shared_entity_pairs'],summary['both_surfaces']),(15,12))
        self.assertEqual(summary['all']['witnessed'],112)

    def test_unconfirmed_records_are_preserved(self):
        docs = c.evidence()
        ids = c.aggregate(docs)['summary']['unconfirmed']
        self.assertEqual(len(ids),8)
        for i in ids:
            atoms = docs[i]['physical']['streams']['atoms']
            first,second = c.run.job(i)['goal'].split('-')
            self.assertEqual(atoms[first][270:280], '3'*10)
            self.assertTrue(atoms[first].endswith('3'*10))
            self.assertFalse(atoms[second].endswith('3'*10))
        self.assertEqual(sum(c.gate.scene(c.run.job(i)['slot']).b=='milk' for i in ids),7)

    def test_reject_fabricated_export_or_replay(self):
        docs = c.evidence()
        forged = deepcopy(c.aggregate(docs))
        forged['summary']['accepted_slots'].append(78)
        with TemporaryDirectory() as d:
            out = Path(d)/'bad'
            self.assertRaises(ValueError,c.export,out,forged)
            self.assertFalse(out.exists())
        docs[-1]['physical']['states']='f'*64
        docs[-1]['replay']=c.sha(c.encode(docs[-1]['physical']))
        self.assertRaises(ValueError,c.aggregate,docs)

    def test_balanced_export(self):
        with TemporaryDirectory() as d:
            out = Path(d)/'new'
            doc = c.check()
            self.assertEqual(c.export(out,doc),'6bc2c85f00789c6e870f6808ed40ec0ccdc2969fedbd342a7c3aacbe5ecea72f')
            rows = c.read(out/'index.json')['entries']
            self.assertEqual(len({r['request'] for r in rows}),106)
            for a,b in zip(rows[::2],rows[1::2],strict=True):
                self.assertEqual(a['scene'],b['scene'])
                self.assertEqual(a['admission'],b['admission'])
                self.assertEqual((a['goal'],b['goal']),('ap-br','ar-bp'))
                self.assertTrue(all((out/r['scene']/r['goal']/'episode.bddl').is_file() for r in (a,b)))
            self.assertRaises(FileExistsError,c.export,out,doc)
