"""Synthetic host, not task evidence. World interaction is neither started nor authorized."""
import csv
import io
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_authority_card as app
from vla_diag_rua_authority_card import encode,pin


def rows(i,j,pass_test):
    gap = app.references()[i]['screens'][0]['start']['gap_um']*(-1 if j else 1)
    sequence = []
    for t in range(280):
        data = [0]*16
        data[14] = 7
        if pass_test:
            data[4*j] = gap*min(t,130)//130
            data[12] = 1<<j if t<=130 else 0
        sequence.append(data)
    return sequence


def demo():
    """Four invented comparisons exercise all four cells of the transition table."""
    plan = app.manifest([0,4],pin('fictional'))
    out = []
    for k,start in enumerate(plan['roster']):
        i = start['index']
        for j in (0,1):
            for mode in app.MODES:
                ok = bool(k if mode=='direct' else j)
                grant = bool(k!=j and mode=='hybrid')
                raw = pin([i,j,ok])
                m = dict(key=pin([i,j,mode]),start=start['start'],raw=raw,states=raw,sim_us=14000000,
                         signals=rows(i,j,ok),commands=raw)
                out.append(dict(mode=mode,request=start['requests'][j],policy=plan['policy'],front=start['front'],reads=1,
                                packets=[pin([i,j])]*2,proposals=[dict(commands=pin([i,j,bool(v)]),quadrant=None)
                                                                for v in (k,j)],request_grant=k!=j,
                                owners='S'*160+'B'*120 if grant else 'B'*280,
                                return_reason='scheduled' if grant else None,
                                clock=dict(zip(app.DURATIONS,[1200,200,300,400,300,275,350],strict=True)),
                                motion=m,replay=pin(m),status='executed'))
    return dict(plan=plan,trials=out)


def check(doc):
    return app.report(doc,pin(doc['plan']),pin(doc))


class CardTests(unittest.TestCase):
    def test_all_four_cells(self):
        card,data = check(demo())
        self.assertEqual(card['paired'],dict(n=4,both_fail=1,rescue=1,harm=1,both_pass=1))
        self.assertEqual(card['changes']['n'],2)
        self.assertEqual(card['modes']['direct']['both_roles'],1)
        self.assertEqual(card['modes']['hybrid']['both_roles'],0)
        self.assertEqual(card['modes']['hybrid']['selection']['reported'],0)
        self.assertEqual(card['modes']['hybrid']['timing']['wait_ns'],2800)
        self.assertEqual(card['interval']['change'],0)
        self.assertEqual([card['interval'][k] for k in ('lower','upper')],[-2,2])
        self.assertEqual([g['leave_out'] for g in card['graphs']],[[-1,2],[1,2]])
        self.assertEqual(len(list(csv.DictReader(io.StringIO(app.table(data).decode())))),4)
        self.assertNotIn(b'<script',app.html(card,data))

    def test_registration(self):
        for ids in ([24,24],[1],[10,27],[46,70],[24,False],[10,100],[9,8]):
            self.assertRaises(ValueError,app.manifest,ids,'a'*64)

    def test_incomplete_and_duplicate(self):
        for mutate in [lambda d:d.pop(),lambda d:d.reverse(),lambda d:d.__setitem__(2,d[0])]:
            doc = demo()
            mutate(doc['trials'])
            self.assertRaises(ValueError,check,doc)
        doc = demo()
        o = doc['trials'][1]
        o['motion']['key'] = doc['trials'][0]['motion']['key']
        o['replay'] = pin(o['motion'])
        self.assertRaises(ValueError,check,doc)

    def test_different_controller(self):
        for name,bad in [('request_grant',True),('packets',['a'*64,'f'*64]),('policy',pin('substitute')),
                         ('front',pin(None)),('reads',2),('status','unknown_execution'),('replay','f'*64)]:
            doc = demo()
            doc['trials'][1][name] = bad
            self.assertRaises(ValueError,check,doc)
        doc = demo()
        doc['trials'][0]['proposals'][1]['quadrant'] = 2
        self.assertRaises(ValueError,check,doc)

    def test_reused_delivery(self):
        doc = demo()
        for k in (2,3):
            doc['trials'][k]['packets'] = doc['trials'][0]['packets']
        self.assertRaises(ValueError,check,doc)

    def test_clock(self):
        for name in app.DURATIONS:
            doc = demo()
            doc['trials'][1]['clock'][name] += 1000
            self.assertRaises(ValueError,check,doc)

    def test_owner_and_feedback(self):
        for bad in ('B'*280,'S'*280,'B'+'S'*159+'B'*120):
            doc = demo()
            doc['trials'][3]['owners'] = bad
            self.assertRaises(ValueError,check,doc)

    def test_same_action_different_resolution(self):
        doc = demo()
        trial = doc['trials'][1]
        trial['motion']['signals'] = rows(0,0,True)
        trial['replay'] = pin(trial['motion'])
        self.assertRaises(ValueError,check,doc)

    def test_splice_byte_check(self):
        import struct
        brain = bytes(7840)
        skill = struct.pack('<7f',-0.,.5,-.25,1.,0.,0.,-1.)*280
        owners = 'S'*180+'B'*100
        applied = skill[:5040]+brain[5040:]
        verdict = app.inspect_actions(owners,brain,skill,applied)
        self.assertEqual((verdict['first_change'],verdict['changed_ticks']),(0,180))
        self.assertEqual(app.inspect_actions(owners,brain,brain,brain)['changed_ticks'],0)
        for bad in (brain,skill,applied[28:],bytes(4)+applied[4:]):
            self.assertRaises(ValueError,app.inspect_actions,owners,brain,skill,bad)
        for v in (float('nan'),float('inf'),-2.0):
            self.assertRaises(ValueError,app.inspect_actions,'B'*280,brain,struct.pack('<f',v)+skill[4:],brain)

    def test_packet_and_replay_check(self):
        from hashlib import sha256
        from copy import deepcopy
        plan = demo()['plan']
        frame = bytes(256*256*3)
        # Synthetic fixture only. A modified enrollment is rejected at card registration.
        plan['roster'][0]['front'] = sha256(frame).hexdigest()
        packet = app.task.generate(0,0)[0]['instruction'].encode()+b'\n'+frame
        motion = demo()['trials'][0]['motion']
        tape = bytes(7840)
        motion['commands'] = sha256(tape).hexdigest()
        opts = dict(front=frame,reads=1,received=[packet,packet],proposals=[tape,tape],quadrants=[None,None],
                    requested=False,owners='B'*280,reason=None,clock=demo()['trials'][0]['clock'],
                    applied=tape,motion=motion,replayed=deepcopy(motion))
        inst = app.project_trial(plan,0,0,'direct',**opts)
        self.assertEqual(inst['replay'],pin(motion))
        for changed in [dict(received=[packet,packet[:-1]]),dict(reads=2),dict(replayed=motion),
                        dict(replayed=dict(motion,raw='e'*64)),dict(owners='S'*240+'B'*40)]:
            self.assertRaises(ValueError,app.project_trial,plan,0,0,'direct',**dict(opts,**changed))

    def test_external_pin_and_duplicate_keys(self):
        doc = demo()
        self.assertRaises(ValueError,app.pairs,doc,'0'*64,pin(doc))
        self.assertRaises(ValueError,app.pairs,doc,pin(doc['plan']),'0'*64)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'a.json'
            path.write_bytes(b'{"plan":0,"plan":1}')
            self.assertRaises(ValueError,app.external,path)
            path.write_bytes(encode(doc))
            self.assertEqual(app.external(path),doc)


if __name__=='__main__':
    unittest.main()
