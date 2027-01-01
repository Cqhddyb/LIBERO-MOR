"""Synthetic submissions and public receipts only. No inference, RGB or simulation."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import feedback461 as m
from test461 import fixture


class Reader(unittest.TestCase):
    def setUp(self):
        self.points = []
        for batch in range(4):
            for p in fixture()[0]:
                prefix = str(batch)+'/'
                p['request'] = prefix+p['request']
                p['pair'] = prefix+p['pair']
                p['point'] = p['request']+'/'+p['condition']
                p['mapping'] = {c:m.digest([p['point'],c]) for c in m.CELLS}
                self.points.append(p)
        self.actor = m.digest('illustrative')
        self.ans = {k:True for row in self.points for k in row['mapping'].values()}
        self.doc = dict(actor=self.actor,plan=m.PLAN,answers=self.ans)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'answers.json'

    def submit(self,doc,actor=None,seal=None):
        self.path.write_text(m.canonical(doc),encoding='ascii')
        return m.submission(self.path,actor or self.actor,seal or m.digest(doc))

    def test_does_not_inherit_answers(self):
        picked = self.submit(self.doc)
        a = m.external(self.points,picked)
        m.crosscheck(self.points,picked,a)
        self.assertEqual(a['reused'],0)
        self.assertEqual(a['participant_answers'],128)
        for r in a['rows']:
            self.assertNotIn('original',r)
            self.assertTrue(all(r[c]['answer'] for c in m.CELLS))
        for k in 'PF':
            self.assertEqual(a['paired'][k]['switched'],32)
            self.assertEqual(a['paired'][k]['both_conditions'],0)
            self.assertEqual(a['cells'][k+'-']['harm'],[16,16])
            self.assertEqual(a['cells'][k+'+']['rescue'],[0,16])
        self.assertIsNone(a['pace'])
        self.assertIsNone(a['model_wait_ns'])
        self.assertNotIn('exchange',a)

    def test_nested_pairs_and_lost(self):
        for p in self.points:
            for c,k in p['mapping'].items():
                self.ans[k] = ((p['condition']=='clean')==(c[1]=='+'))
        key = self.points[0]['mapping']['F-']
        self.ans[key] = not self.ans[key]
        a = m.external(self.points,self.ans)
        m.crosscheck(self.points,self.ans,a)
        self.assertEqual(a['paired']['F'],dict(switched=1,both_wordings=31,both_conditions=15,whole_start=7))
        self.assertEqual(a['transitions'],dict(both=63,lost=1,neither=0,gained=0))
        for field,key in [('transitions','lost'),('paired','F'),('cells','P+')]:
            bad = deepcopy(a)
            bad[field][key] = 33
            self.assertRaises(ValueError,m.crosscheck,self.points,self.ans,bad)

    def test_missing_foreign_and_wrong_types(self):
        k = next(iter(self.ans))
        lost = dict(self.ans)
        del lost[k]
        foreign = dict(lost,**{m.digest('foreign'):True})
        for values in (lost,foreign,dict(self.ans,**{k:1})):
            self.assertRaises(ValueError,m.external,self.points,values)
        for doc in (dict(self.doc,answers=lost),dict(self.doc,options={}),dict(self.doc,plan=self.actor),
                    dict(self.doc,answers=dict(self.ans,**{k:0})),dict(self.doc,answers=dict(self.ans,**{k:'true'}))):
            self.assertRaises(ValueError,self.submit,doc)
        self.assertRaises(ValueError,self.submit,self.doc,actor=m.digest('other'))
        self.assertRaises(ValueError,self.submit,self.doc,seal=m.digest('unbound'))

    def test_no_duplicates_or_large_payload(self):
        k = next(iter(self.ans))
        raw = m.canonical(self.doc)
        for text in (raw.replace('"answers":{','"answers":{"'+k+'":false,'), ' '*65537+raw):
            self.path.write_text(text,encoding='ascii')
            self.assertRaises(ValueError,m.submission,self.path,self.actor,m.digest(self.doc))

    def test_no_replacement_for_archived_actor(self):
        spec = m.read(m.HERE/'plan.json')
        with patch.object(m.probe,'locked',return_value=(spec,self.points,[],{})), \
                patch.object(m,'prompts',return_value=self.ans):
            actor = m.digest(spec['actor'])
            doc = dict(self.doc,actor=actor)
            self.submit(doc,actor=actor)
            self.assertRaisesRegex(ValueError,'archived actor',m.evaluate,None,self.path,actor,m.digest(doc))


class PublicEntry(unittest.TestCase):
    def test_cli_uses_only_the_participants_128_replies(self):
        import contextlib
        import io
        import json
        import vla_diag_rua as app
        with TemporaryDirectory() as tmp,app.archive402() as archive:
            path = Path(tmp)/'input.json'
            out = Path(tmp)/'output.json'
            spec,points,jobs,_ = m.probe.locked(archive)
            # Reuse the verified immutable source roster; all joins and scoring still run.
            with patch.object(m.probe,'locked',return_value=(spec,points,jobs,{})):
                prompts = m.question_set(archive)
                self.assertEqual(len(prompts),128)
                self.assertTrue(all(set(x)=={'text','images'} and len(x['images'])==3 for x in prompts.values()))
                actor = m.digest('synthetic answer ledger')
                doc = dict(plan=m.PLAN,actor=actor,answers=dict.fromkeys(prompts,True))
                app.save(path,doc)
                args = ['forecast-score','--pairs-zip',str(archive),'--actor',actor,'--ledger',str(path),
                        '--seal',m.digest(doc),'--out',str(out)]
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    app.main(args)
                received = json.loads(buf.getvalue())
                self.assertFalse(received['example'] or received['certified'])
                self.assertEqual(received['report_sha256'],m.digest(app.read(out)))
                self.assertEqual(received['paired']['P']['switched'],32)
                self.assertIn('Participant-supplied',app.text_card(received))
                self.assertRaises(FileExistsError,app.main,args)
                original = app.forecast(archive)
                self.assertTrue(original['example'])
                self.assertEqual(original['report_sha256'],m.REPORT)
                self.assertEqual(original['paired']['P']['switched'],0)
                self.assertEqual(original['paired']['F']['switched'],32)
                self.assertNotIn('forecast',app.CLI_HOSTS)


if __name__=='__main__':
    unittest.main()
