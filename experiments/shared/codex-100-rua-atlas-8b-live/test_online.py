"""Exercise the external policy with fake bytes only. No physics scores."""
import unittest
import numpy as np
import online as app


class Session(unittest.TestCase):
    def test_new_keys(self):
        self.assertEqual(len({c.key for c in app.PLAN}),40)
        self.assertFalse({c.key for c in app.PLAN} & {c.key for c in app.live.PLAN})

    def test_three_receipts_and_declaration(self):
        for declaration in ('DONE','FAILED','INVALID'):
            words = ['PUDDING','BASKET','RETRY',declaration]
            requests = []
            def peer(reply):
                if type(reply) is dict:
                    requests.append(reply['choice'])
                if len(requests)==4:
                    return b'{}'
                rgb = np.full((2,256,256,3),len(requests),np.uint8)
                return app.wire.pack(app.PLAN[0].meta(requests, .5),rgb)
            def infer(packet):
                k,prompt,_ = app.wire.unpack(packet)
                return dict(prompt=app.sha(prompt.encode()),input_tokens=22,reply=dict(
                    choice=words[k],tokens=2,query=app.sha(packet),response='b'*64,ms=.001))
            result = app.session(0,peer,infer)
            trace = result['trace']
            self.assertEqual(requests,words)
            self.assertEqual([e['executed_steps'] for e in trace['events'] if e['op']=='action'],[140,100,40])
            self.assertEqual(trace['timing']['simulation_steps'],280)
            self.assertEqual(trace['declaration'],'done' if declaration=='DONE' else 'give_up')
            self.assertEqual(trace['events'][-1]['declaration_source'],'adapter' if declaration=='INVALID' else 'agent')
            self.assertFalse(trace['autonomous_success'])
            self.assertEqual(result['manifest']['surface_manifest']['files']['policy.py'],
                             app.sha((app.HERE/'worker.py').read_bytes().replace(b'\r\n',b'\n')))
