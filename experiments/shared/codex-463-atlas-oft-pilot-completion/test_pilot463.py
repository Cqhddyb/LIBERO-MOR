"""Only public kit metadata and synthetic messages; no model, simulator or device."""
from contextlib import ExitStack
from copy import deepcopy
from io import BytesIO
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import tandem463 as team
from tandem463 import host as h, wire as w, pin
import test_duplex459 as f
from test_duplex459 import Memory
from transport459 import RESET


def fixture():
    x, pair = f.fixture()
    jobs, hashes = [None]*410, [None]*410
    batch = []
    for i in h.SLOTS:
        job, rec, trial = deepcopy(pair[i%2])
        name = f'quiz-{i}'
        rec['task'].update(start_id=f'pair-{i//2}', request_id=name, instruction=name)
        job.update(slot=i, request=name, key=h.panel.trial_key(rec['task'],x.actor))
        jobs[i],hashes[i] = job,pin(rec)
        batch.append((job,rec,trial))
    x.plan.update(jobs=jobs,records=hashes)
    return x, batch


class Roster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        root = Path(cls.tmp.name).resolve()/'full'
        h.panel.entry.kit.export(root,'full')
        cls.plan, cls.batch = h.roster(root)

    def test_scope(self):
        self.assertEqual((h.CLAIMS,h.REPLIES),(732,711))
        self.assertEqual(pin([t for t,_,_ in self.batch]),
                         '941ee2d96500483e59266ed42fcb5b8e17c589631f89430332106e57ff0c884c')
        self.assertEqual([r['layer'] for _,r,_ in self.batch],['original']*6+['low']*4)
        ids = team.identities(self.plan,self.batch)
        self.assertEqual(len(set(ids.values())),2)
        self.assertFalse(set(ids.values()).intersection(self.plan['blocked_other_keys']))

    def test_shifted_skipped_or_extra(self):
        jobs = self.batch
        for wrong in [jobs[1:],jobs[::-1],jobs+[jobs[0]],jobs[:8]+jobs[:2],
                      [(self.plan['jobs'][0],None,None)]+jobs[1:]]:
            self.assertRaises(ValueError,team.identities,self.plan,wrong)

    def test_global_index_not_pilot_offset(self):
        with patch.object(h,'roster',return_value=(self.plan,list(reversed(self.batch)))):
            for j,r,t in self.batch:
                self.assertEqual(h.for_replay(None,j['slot']),(j,r,t))
            for i in [*range(12),-1,84.,True,332,333,336,410]:
                self.assertRaises(ValueError,h.for_replay,None,i)

    def test_reject_shifted_views_and_start(self):
        a,b = (self.batch[i][1] for i in [0,1])
        for path,k in [('task','seed'),('task','start_id'),('expected','rgb'),('expected','trace')]:
            bad = deepcopy(b)
            bad[path][k] = 'other'
            self.assertRaises(ValueError,h.match,a,bad)
        self.assertRaises(ValueError,h.match,a,a)

    def test_ack_reused_or_truncated(self):
        job = self.batch[0][0]
        key = job['key']
        events = w.line(dict(stage='physical',key=key,payload=None))
        log = Memory()
        with patch.object(h,'roster',return_value=(self.plan,self.batch)):
            for _ in range(2):
                self.assertRaises(ValueError,w.coordinate,None,BytesIO(events),BytesIO(),
                                  f.f.handshake(self.plan['actor']),log,lambda:None,None)
                self.assertEqual(list(log.db),[key])
                self.assertEqual(len(log.db[key]),3)

    def test_old_history_refusal(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            active,prior = root/'active',root/'first'
            active.mkdir()
            prior.mkdir()
            key = pin('old artificial image')
            old = h.relay.Journal(prior,[])
            old.claim(key,key,0,b'input')  # no reply
            live = h.relay.Journal(active,[prior])
            self.assertRaises(ValueError,live.claim,key,pin('new'),8,b'input')
            self.assertEqual(list(active.iterdir()),[])


class Stream(unittest.TestCase):
    def test_gate_before_second_prediction(self):
        for changed in ('proprio','rgb','none'):
            starts,sent = {},[]
            for slot in [84,85]:
                checked = w.matched_request(sent.append,starts,slot)
                checked(RESET)
                state = dict(instruction=str(slot),pos=1 if slot==85 and changed=='proprio' else 0)
                blob = w.line(dict(state=state))+(b'b' if slot==85 and changed=='rgb' else b'a')
                if slot==85 and changed!='none':
                    self.assertRaises(ValueError,checked,blob)
                    self.assertEqual(len(sent),3)
                else:
                    checked(blob)
            self.assertEqual(starts,{})

    def exercise(self, fail=False):
        x,batch = fixture()
        db,errors,observed,issued,processed = Memory(),[],[],[],[]
        def exchange(data):
            if data==RESET:
                self.fake = f.f.Fake()
            key = next(reversed(db.db))
            self.assertEqual(db.db[key][2],w.sha(data))
            return self.fake(key,data)
        def replay(kit,root,ticket,physics):
            if fail:
                raise ValueError('bad replay')
            processed.append(ticket['slot'])
            return f.child(kit,root,ticket,physics)
        def admit(kit,r,trial,index,egl):
            self.assertEqual(issued,processed)
            issued.append(index)
            return SimpleNamespace(close=lambda:None),r['expected']
        with TemporaryDirectory() as tmp, ExitStack() as stack:
            def channel():
                left,right = os.pipe()
                return stack.enter_context(os.fdopen(left,'rb')),stack.enter_context(os.fdopen(right,'wb'))
            for obj,name,new in [(h,'roster',lambda k:(x.plan,batch)),(h,'handover',admit),
                    (h.reset,'configure',lambda p:h.camera.cpu.STACK),(h.sim,'episode',f.motion),
                    (f.f.t,'PLAN',pin(x.plan)),(h,'separate',replay),(f.h.breadth,'checked_trial',lambda *a:{}),
                    (f.h.components,'validate_events',lambda *a:None),(h.panel.receipts,'check',lambda *a:None)]:
                stack.enter_context(patch.object(obj,name,new))
            stack.enter_context(patch.dict(os.environ,{'MUJOCO_EGL_DEVICE_ID':'7'}))
            c_read,h_write = channel()
            h_read,c_write = channel()
            def stub():
                try:
                    observed.append(w.physical(None,Path(tmp).resolve()/'synthetic',7,h_read,h_write,lambda:None))
                except BaseException as error:
                    errors.append(error)
                finally:
                    h_write.close()
            job = Thread(target=stub,daemon=True)
            job.start()
            args = (None,c_read,c_write,x.handshake,db,lambda:None,exchange)
            try:
                if fail:
                    self.assertRaises(ValueError,w.coordinate,*args)
                else:
                    result = w.coordinate(*args)
            finally:
                c_write.close()
                job.join(6)
            self.assertFalse(job.is_alive())
            if fail:
                self.assertEqual([str(e) for e in errors],['bad replay'])
                self.assertEqual(issued,[84])
                self.assertEqual(len(db.db),73)
                self.assertEqual(len(db.db[w.replay_key(batch[0][0]['key'])]),3)
            else:
                self.assertEqual(errors,[])
                self.assertEqual([result['seal']],observed)
                self.assertEqual(issued, list(h.SLOTS))
                self.assertEqual(issued,processed)
                self.assertEqual(len(db.db),730)
                self.assertTrue(all(len(v)==4 for v in db.db.values()))
                self.assertEqual(c_read.read(1),b'')

    def test_all_700(self):
        self.exercise()

    def test_failed_replay_stops_next_direction(self):
        self.exercise(True)


if __name__=='__main__':
    unittest.main()
