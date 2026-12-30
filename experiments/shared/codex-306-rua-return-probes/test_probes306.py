"""Fixtures, not model results. Requires Python 3.10+ standard library only."""
import base64
import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam306 as e
from exam306 import api, pin, sha, host


def fixture():
    rows = []
    for f in api.BINS:
        for key in api.FIELDS:
            for t in ((None,) if key=='location' else api.BINS):
                value = dict(location=f=='basket',intent=t=='basket',mismatch=f!=t,retry=f!=t)[key]
                rows.append(dict(reset='a',frame=f,actual=f,target=t,field=key,
                                 direct=str(value).lower(),reverse=str(not value).lower()))
    return rows


def artificial():
    plan = e.build('dev')[0]
    gate = e.json.loads(e.raw(e.OLD/'gate.json'))
    gate['profile']['runner'] = sha(e.SOURCES['worker306.py'])
    gate['anchor'] = e.ANCHOR
    calls, waits = [], []
    for q in plan['requests']:
        note = dict(question=q['key'],packet=pin(['fixture',q['key']]))
        calls.append(dict(note,prompt=sha(q['text'].encode()),token_digest=pin(q['text']),input_tokens=33,
                          logits=[2.,1.],answer='false',local_ns=20))
        waits.append(dict(note,reply=pin(dict(question=q['key'],answer='false')),wait_ns=23))
    return dict(gate=gate,calls=calls,host=waits,plan=pin(plan),phase='dev')


class TestProbes(unittest.TestCase):
    def test_perfect(self):
        card = api.summarize(fixture())
        self.assertEqual((card['questions'],card['resets'],card['images']),(28,1,2))
        for k,d in card['fields'].items():
            self.assertEqual(d['both_correct'],2 if k=='location' else 4)
            for axis in ('change_frame','change_goal'):
                if axis in d:
                    self.assertEqual(d[axis]['total'],d[axis]['both_correct_under_both_codes'])
        self.assertEqual(card['intersections']['wrong_bin']['all_four'],2)

    def test_constant(self):
        for bit in ('true','false'):
            result = api.summarize([dict(x,direct=bit,reverse=bit) for x in fixture()])
            for d in result['fields'].values():
                self.assertEqual(d['literal_same'],d['total'])
                self.assertEqual(d['direct']['literal_true'],d['total'] if bit=='true' else 0)
                self.assertEqual(d['reverse']['correct'],d['total']//2)
                self.assertEqual(d['both_correct'],0)

    def test_tie_is_not_a_hold(self):
        result = api.summarize([dict(x,reverse='INVALID') for x in fixture()])
        for d in result['fields'].values():
            self.assertEqual((d['one_or_more_invalid'],d['both_correct'],d['literal_same']), (d['total'],0,0))
            self.assertEqual(d['reverse']['valid'],0)

    def test_unknown_and_opposite(self):
        rows = [dict(x,actual='unconfirmed') if x['frame']=='basket' else x for x in fixture()]
        result = api.summarize(rows)
        self.assertEqual(result['fields']['intent']['both_correct'],4)
        self.assertEqual(result['fields']['location']['scorable'],1)
        self.assertEqual(result['fields']['retry']['change_frame']['opposite_truth'],0)
        self.assertEqual(result['fields']['retry']['change_goal']['opposite_truth'],1)
        self.assertEqual(result['intersections']['unknown']['n'],2)

    def test_missing_duplicate_or_crossed(self):
        rows = fixture()
        for z in ([], rows[:7], rows[:-1], rows+[rows[-1]], rows[1:]+[rows[1]]):
            with self.assertRaises(ValueError):
                api.summarize(z)
        for fix in (dict(actual='basket'),dict(target='basket'),dict(direct='TRUE'),dict(reset='b'),
                    dict(extra=1),dict(frame=''),dict(field='action')):
            with self.assertRaises(ValueError):
                api.summarize([dict(rows[0],**fix)]+rows[1:])

    def test_conditional(self):
        data = [dict(r,reverse=r['direct']) if r['field']=='retry' else r for r in fixture()]
        card = api.summarize(data)['intersections']['ready']
        self.assertEqual((card['inputs_and_comparison'],card['comparison_not_retry'],card['all_four']),(2,2,0))

    def test_prompt_does_not_supply_location(self):
        text = 'put the apple in the basket and the cup in the wooden tray'
        with self.assertRaises(ValueError):
            api.prompt('apple',text,'location','direct')
        for field in api.FIELDS:
            for code in api.CODES:
                msg = api.prompt('apple',None if field=='location' else text,field,code)
                self.assertEqual(text in msg,field!='location')
                self.assertIn('selection.', msg)
                self.assertNotIn('wrong_bin',msg)
        with self.assertRaises(ValueError):
            api.prompt('apple',text+'\nmetadata','intent','direct')

    def test_worker_accepts_only_probes(self):
        # Rebuild the exact enrolled peer in an isolated temporary directory.
        import importlib.util
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp)/'worker306.py'
            file.write_bytes(e.SOURCES[file.name])
            spec = importlib.util.spec_from_file_location('probe_peer',file)
            w = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(w)
            gate = artificial()['gate']
            self.assertEqual(w.gate(gate['profile'],gate['checks'])['anchor'],e.ANCHOR)
            rgb = base64.b64encode(bytes(2*w.SIZE)).decode('ascii')
            msg = e.build('dev')[0]['requests'][0]['text']
            packet = dict(rgb=rgb,text=msg)
            self.assertEqual(w.unpack(w.encode(packet))[1],msg)
            for altered in (dict(packet,label='tray'),dict(packet,text=msg.replace('selection','retry_first'))):
                with self.assertRaises(ValueError):
                    w.unpack(w.encode(altered))

    def test_actual_frames_in_order(self):
        doc = artificial()
        card = e.score('dev',doc)
        self.assertEqual(card['questions'],112)
        self.assertEqual(card['fields']['location']['total'],8)
        self.assertEqual(card['fields']['location']['scorable'],7)
        self.assertEqual(card['fields']['retry']['scorable'],14)
        self.assertEqual(card['fields']['mismatch']['both_correct'],0)
        self.assertEqual(card['fields']['intent']['change_goal']['opposite_truth'],8)

    def test_tamper(self):
        doc = artificial()
        for path,k,v in (('host','packet',pin(3)),('host','wait_ns',19),('calls','answer','true'),
                         ('calls','logits',[1.,9.]),('calls','local_ns',0),('calls','prompt',pin('x'))):
            data = copy.deepcopy(doc)
            data[path][0][k] = v
            with self.assertRaises(ValueError):
                e.score('dev',data)
        for key in ('calls','host'):
            data = copy.deepcopy(doc)
            data[key].pop()
            with self.assertRaises(ValueError):
                e.score('dev',data)
        doc['gate']['checks'][0]['logits'][0] += 1
        with self.assertRaises(ValueError):
            e.score('dev',doc)


if __name__=='__main__':
    unittest.main()
