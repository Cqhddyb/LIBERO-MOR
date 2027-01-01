"""Only public archived measurements and synthetic Boolean controls. No policy or simulator."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[3]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua as app
import vla_diag_rua_tool_score as tools


class ToolEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = tools.read(tools.STUDY/'ledger.json')

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name)/'trial.json'
        self.out = Path(temp.name)/'card.json'

    def command(self,*args):
        return subprocess.check_output([sys.executable,'-B','-I','-S',str(SCRIPTS/'vla_diag_rua.py'),*args],timeout=75)

    def save(self,payload):
        self.file.write_text(json.dumps(payload),encoding='ascii')
        return tools.pin(payload)

    def test_archived(self):
        lines = self.command('example','tool','--text','--out',str(self.out))
        self.assertIn(b'Advice reversed: action flips 4/60, followed both 3',lines)
        original = self.out.read_bytes()
        doc = json.loads(original)
        self.assertEqual(tools.pin(doc),tools.REPORT)
        self.assertEqual(len(doc['records']),64)
        with patch.object(tools.study,'check',return_value=doc):
            self.assertRaises(FileExistsError,tools.report,output=self.out)
            self.assertEqual(self.out.read_bytes(),original)
            with patch.object(tools,'REPORT','f'*64):
                self.assertRaises(ValueError,tools.report)

    def test_submission_separates_baseline(self):
        ledger = dict(self.raw,actor='d'*64,answers={k:True for k in self.raw['answers']})
        seal = self.save(ledger)
        card = json.loads(self.command('tool-score','--ledger',str(self.file),'--actor',ledger['actor'],'--seal',seal))
        self.assertEqual(card['actor'],ledger['actor'])
        self.assertFalse(card['example'] or card['certified'] or card['new_physical_trials'] or card['new_model_calls'])
        outcome = card['outcomes']
        self.assertNotIn('unaided',outcome['arms'])
        self.assertIsNone(outcome['add_tool'])
        self.assertEqual(outcome['arms']['aligned']['correct'],32)
        self.assertEqual(outcome['opposite_advice']['flips'],0)
        self.assertIn('No matched unaided baseline',app.text_card(card))

    def test_binding(self):
        actor = self.raw['actor']
        self.assertRaises(ValueError,tools.report,self.file,actor,'f'*64)
        seal = self.save(self.raw)
        self.assertEqual(tools.submission(self.file,actor,seal),self.raw)
        self.assertRaises(ValueError,tools.report,self.file,'e'*64,seal)
        self.assertRaises(ValueError,tools.report,self.file,actor,'e'*64)
        changed = dict(self.raw,answers=dict(self.raw['answers']))
        k = next(iter(changed['answers']))
        changed['answers'][k] = not changed['answers'][k]
        self.assertRaisesRegex(ValueError,'archived identity',tools.report,self.file,actor,self.save(changed))
        changed['answers'][k] = 1
        self.assertRaises(ValueError,tools.report,self.file,actor,self.save(changed))
        changed['answers'].pop(k)
        self.assertRaises(ValueError,tools.report,self.file,actor,self.save(changed))

    def test_duplicate_size_and_scope(self):
        self.file.write_bytes(b'{"answers":{"a":false,"a":true}}')
        self.assertRaisesRegex(ValueError,'duplicate ledger field',tools.submission,self.file,'d'*64,'e'*64)
        self.file.write_bytes(b' '*65537)
        self.assertRaisesRegex(ValueError,'too large',tools.submission,self.file,'d'*64,'e'*64)
        self.assertNotIn('tool',app.CLI_HOSTS)
        self.assertRaises(ValueError,app.main,['example','tool','--pairs-zip','unused.zip'])


if __name__=='__main__':
    unittest.main()
