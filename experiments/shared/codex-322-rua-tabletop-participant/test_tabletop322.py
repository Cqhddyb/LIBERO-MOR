"""Offline protocol tests only. The in-memory fixtures are not participant submissions."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_tabletop_participant as e
from vla_diag_rua_tabletop_participant import pin,h,bridge,wire


def fixture(plan,i,n=3):
    # Retain the scripted physical paths and event contents. Create toy session IDs for this test only.
    q,t,_ = e.inputs()[i]
    row = e.panel.read(e.FIXTURE/'fixture.json.gz')[i]
    reg = row['registration'] = e.v1.registration(plan,q,row['registration']['state'])
    d = row['receipt']
    d.update(session=reg['session'],registration=pin(reg))
    if n<3:
        # Stop at a real boundary rather than assigning an unexecuted terminal outcome.
        d.update(returns=d['returns'][:n],decisions=d['decisions'][:n],simulated_us=14_000_000*n,
                 arm=None,evidence=None,outcome=None)
        row['events'] = row['events'][:n]
        row['camera']['productions'] = row['camera']['productions'][:2*n]
        event,decision = row['events'][-1],d['decisions'][-1]
        last = event['calls'][-1]
        last.update(answer='INVALID',reply=h.sha(bridge.reply(last['question'],'INVALID')))
        event['reply'] = h.sha(bridge.reply(event['host'],'INVALID'))
        decision.update(value='INVALID',reply=event['reply'])
        idx = 4*(i//2)+(2 if d['decisions'][0]['value']=='true' else 0)
        truth = e.panel.read(e.panel.CONTROL/'pilot.json.gz')[idx]['physical']
        row['physical'] = pin({k:truth[k][:n] for k in ('commands','states','ends')})
        row['replay'].update(ticks=n*280,physical=row['physical'],images=row['replay']['images'][:n])
    begin = dict(session=reg['session'],state=reg['state'],chain=reg['chain'],owner='supervisor',tick=0,sim_us=0)
    op = ('first',q['initial'][1])
    for j,g in enumerate(d['returns']):
        g['grant'] = pin(dict(begin=begin,operation=list(op),end=280*(j+1)))
        g['end']['session'] = reg['session']
        begin = g['end']
        if j<2:
            choice = d['decisions'][j]
            choice.update(grant=g['grant'],boundary=pin(begin))
            for sample in row['camera']['productions'][2*j:2*j+2]:
                sample['boundary'] = choice['boundary']
            if choice['value']!='INVALID':
                op = e.v1.api.operation(q['initial'],choice['field'],choice['value'])
    return row


class Participant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = e.make_plan(pin('test-only'),pin('not-an-executable'))
        cls.rows = [fixture(cls.plan,i) for i in range(16)]

    def score(self,rows,worker=None):
        doc = dict(plan=self.plan,records=rows,digest=pin(rows))
        return e.score(doc,pin(self.plan),pin(doc),worker)

    def test_plan_or_executable_change(self):
        self.assertFalse({'torch','mujoco','libero','robosuite'}&sys.modules.keys())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve()/'peer'
            path.write_bytes(b'test')
            a = e.freeze(pin('test'),path)
            e.check_plan(a,pin(a))
            path.write_bytes(b'different')
            self.assertNotEqual(a,e.freeze(pin('test'),path))
            self.assertRaises(ValueError,e.check_plan,dict(a,timeout_s=121),pin(a))
            self.assertRaises(ValueError,e.freeze,pin('test'),Path('peer'))
        self.assertRaises(ValueError,self.score,e.panel.read(e.FIXTURE/'fixture.json.gz'))
        self.assertRaises(ValueError,self.score,self.rows,dict(gate={},calls=[]))

    def test_full_with_wrong_destinations(self):
        value = self.score(self.rows)
        self.assertEqual(value['grants']['returned_on_tick'],48)
        self.assertEqual(value['ticks'],13440)
        self.assertEqual(value['fresh_pair_renders'],64)
        self.assertEqual(value['replay_pair_renders'],32)
        self.assertEqual(value['score']['total']['second_ok'],8)
        self.assertEqual(value['adapter']['peer_calls'],48)
        self.assertEqual(value['repeated_inner'],8)
        self.assertIsNone(value['timing']['worker_per_call'])
        self.assertEqual(value['first']['both_readouts_correct']+value['first']['both_wrong_action_correct'],
                         value['score']['total']['first_ok'])
        for groups in value['switches'].values():
            self.assertEqual(groups['strict']['physical']['must_switch'],6)
            self.assertEqual(groups['witnessed']['physical']['must_switch'],4)

    def test_censored_at_either_return(self):
        rows = deepcopy(self.rows)
        rows[1] = fixture(self.plan,1,1)
        rows[8] = fixture(self.plan,8,2)
        rows[4] = fixture(self.plan,4,2)
        summary = self.score(rows)
        self.assertEqual(summary['grants']['by_boundary'],[16,15,13])
        self.assertEqual(summary['adapter']['peer_calls'],47)
        self.assertEqual(summary['timing']['sim']['total'],44*14_000_000_000)
        self.assertEqual(summary['score']['total']['n'],16)
        self.assertEqual(summary['grants']['first_invalid'],1)
        self.assertEqual(summary['grants']['second_invalid'],2)
        rows[1]['receipt']['outcome'] = self.rows[1]['receipt']['outcome']
        self.assertRaises(ValueError,self.score,rows)

    def test_misbound_truncated_or_tampered(self):
        self.assertRaises(ValueError,self.score,self.rows[1:])
        self.assertRaises(ValueError,self.score,[self.rows[1],*self.rows[1:]])
        for path,value in [(('events',1,'calls',0,'packet'),pin(1)),(('events',0,'calls',1,'answer'),'INVALID'),
                           (('camera','hits'),1),(('replay','ticks'),560),(('receipt','returns',0,'confirmed'),279),
                           (('events',0,'calls',0,'wait_ns'),51*10**9),(('receipt','simulated_us'),42_000_001),
                           (('registration','state'),pin(2)),(('receipt','decisions',1,'value'),'INVALID')]:
            rows = deepcopy(self.rows)
            obj = rows[0]
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] = value
            with self.subTest(path=path):
                self.assertRaises(ValueError,self.score,rows)
        rows = deepcopy(self.rows)
        rows[0]['physical'] = rows[0]['replay']['physical'] = pin('tampered')
        self.assertRaises(ValueError,self.score,rows)

    def test_two_wrong_reads_are_not_two_correct_reads(self):
        q = e.inputs()[0][0]
        self.assertEqual(q['goal'][1],'p')
        def read(state,a,b):
            return e.first_readouts(q,state,dict(calls=[dict(answer=a),dict(answer=b)]))
        self.assertTrue(read('wrong_bin','false','true')['both_wrong_action_correct'])
        self.assertTrue(read('ready','false','false')['both_readouts_correct'])
        self.assertFalse(read('unconfirmed','true','true')['both_wrong_action_correct'])
        self.assertFalse(read('wrong_bin','INVALID','true')['both_wrong_action_correct'])

    def test_no_control_read_in_enrollment_or_online_validation(self):
        original = Path.read_bytes
        def restricted(path):
            if path.parent==e.panel.CONTROL and path.suffix in ('.gz','.json'):
                raise AssertionError('outcome accessed')
            return original(path)
        with patch.object(Path,'read_bytes',restricted):
            e.inputs.cache_clear()
            e.panel.panel.cache_clear()
            e.reference.roster.cache_clear()
            e.check_plan(self.plan,pin(self.plan))
            e.validate(self.plan,self.rows)
            self.assertRaises(AssertionError,self.score,self.rows)

    def test_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'one.gz'
            p.write_bytes(e.gzip.compress(wire.encode(self.plan)+b'\n'))
            self.assertEqual(e.archive(p),self.plan)
            p.write_bytes(e.gzip.compress(b'{"x":1,"x":2}\n'))
            self.assertRaises(ValueError,e.archive,p)

    def test_ledger_seal_and_missing_8b_calls(self):
        plan = e.make_plan(e.EIGHT,self.plan['config']['peer'])
        rows = [fixture(plan,i) for i in range(16)]
        doc = dict(plan=plan,records=rows,digest=pin(rows))
        self.assertRaises(ValueError,e.score,doc,pin(plan),pin(doc))
        self.assertRaises(ValueError,e.score,doc,pin(plan),pin('other ledger'))


if __name__=='__main__':
    unittest.main()
