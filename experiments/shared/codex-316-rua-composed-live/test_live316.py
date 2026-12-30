from copy import deepcopy
from io import BytesIO
from itertools import product
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import selftest316 as demo
from selftest316 import app, answer, config, host, packet, pin, sample, sha, wire


def echo(answers,seen):
    values = iter(answers)
    def ask(line):
        seen.append(packet.unpack(line))
        return answer(line,next(values))
    return ask


def exchange():
    calls = []
    packets = [sample(j) for j in range(2)]
    ask = echo(['true','false','false'],calls)
    results = [app.bridge(line,ask,'composed','direct') for line in packets]
    replies,events = map(list,zip(*results))
    return demo.host_rows(packets,replies,events),events,config()


class Bridge(unittest.TestCase):
    def test_process_and_intentional_mistake(self):
        self.assertEqual(demo.demo(),dict(synthetic=True,model=False,physics=False,score=None,
                                          outer=2,inner=3,commands=['true','false']))

    def test_two_codings_and_no_default_on_ties(self):
        for code in app.probe.CODES:
            for a,b in product(app.probe.ANSWERS,repeat=2):
                expected = 'INVALID' if 'INVALID' in (a,b) else ('true' if a!=b else 'false')
                self.assertEqual(app.decision('retry_first','composed',code,[a,b]),expected)
                for rule in ['retry','mismatch']:
                    single = ('INVALID' if a=='INVALID' else str((a=='true')==(code=='direct')).lower())
                    self.assertEqual(app.decision('retry_first',rule,code,[a]),single)
                    self.assertEqual(app.decision(app.SECOND,rule,code,[b]),b)

    def test_location_blindness_and_fresh_second(self):
        calls = []
        ask = echo(['false']*5,calls)
        other = 'put the soap in the basket and the milk in the wooden tray'
        for request in [sample(0),sample(0,user=other),sample(1)]:
            app.bridge(request,ask,'composed','reverse')
        self.assertEqual(calls[0],calls[2])
        self.assertNotIn('milk',calls[0][0])
        self.assertNotEqual(calls[1][0],calls[3][0])
        self.assertEqual(calls[0][1:],calls[1][1:])
        self.assertNotEqual(calls[0][1:],calls[4][1:])
        self.assertEqual(calls[4],packet.unpack(sample(1)))
        self.assertEqual(calls[1][0],app.probe.prompt('soap',demo.USER,'intent','reverse'))

    def test_nested_times_and_missing_compute(self):
        rows,events,cfg = exchange()
        result = app.verify(rows,events,cfg)
        self.assertEqual(result['calls_by_field'],dict(location=1,intent=1,second_to_basket=1))
        self.assertIsNone(result['model_compute_ns'])
        self.assertEqual(result['host_wait_ns']-result['peer_exchange_within_wait_ns'],2000000)
        for k in [0,False,10**20]:
            bad = deepcopy(events)
            bad[0]['calls'][1]['wait_ns'] = k
            self.assertRaises(ValueError,app.verify,rows,bad,cfg)

    def test_missing_extra_and_changed_record(self):
        rows,events,cfg = exchange()
        for bad in [events[:1],events+events,events[::-1]]:
            self.assertRaises(ValueError,app.verify,rows,bad,cfg)
        for mutate in [lambda e:e[0]['calls'].reverse(),lambda e:e[0]['calls'].pop(),
                       lambda e:e[1].update(views=e[0]['views']),lambda e:e[0].update(field='second_to_basket'),
                       lambda e:e[1]['calls'][0].update(packet=pin('other')),lambda e:e[0].update(extra=0),
                       lambda e:e[0]['calls'][0].update(answer='false')]:
            bad = deepcopy(events)
            mutate(bad)
            self.assertRaises(ValueError,app.verify,rows,bad,cfg)
        self.assertRaises(ValueError,app.verify,rows+rows,events+events,cfg)

    def test_malformed_data_not_a_refusal(self):
        for ask in [lambda p:answer(p,'wait'),lambda p:app.reply(pin('foreign'),'true'),
                    lambda p:answer(p,'true')+b'\n',lambda p:b'{}\n']:
            self.assertRaises(ValueError,app.bridge,sample(0),ask,'retry','direct')
        illegal = json.loads(sample(0))|{'goal':'tray'}
        self.assertRaises(ValueError,app.bridge,wire.encode(illegal)+b'\n',None,'retry','direct')

    def test_invalid_first_uses_two_calls_but_no_second_return(self):
        with TemporaryDirectory() as folder:
            log = Path(folder)/'events'
            calls,sink = [],BytesIO()
            app.serve(BytesIO(sample(0)),sink,log,echo(['INVALID','true'],calls),config())
            self.assertEqual(len(calls),2)
            self.assertEqual(json.loads(sink.getvalue())['answer'],'INVALID')
            self.assertRaises(FileExistsError,app.serve,BytesIO(sample(0)),sink,log,None,config())

    def test_outer_sequence_fails_before_repeated_delivery(self):
        for source,expected in [(sample(1),0),(sample(0)*2,2),(sample(0),2),
                                (sample(0)+sample(1,user=demo.USER.replace('soap','salt')),2),
                                (sample(0)+sample(1)+sample(0),3)]:
            with TemporaryDirectory() as folder:
                calls = []
                self.assertRaises(ValueError,app.serve,BytesIO(source),BytesIO(),Path(folder)/'out',
                                  echo(['false']*5,calls),config())
                self.assertEqual(len(calls),expected)

    def test_identify_and_seal(self):
        with TemporaryDirectory() as folder:
            log = Path(folder)/'events'
            cfg = config()
            app.serve(BytesIO(sample(0)+sample(1)),BytesIO(),log,echo(['false']*3,[]),cfg)
            key = sha(log.read_bytes())
            self.assertEqual(app.read_log(log,pin(cfg),key)[0],cfg)
            for other in [config(code='reverse'),config(rule='retry'),dict(cfg,peer=pin('different'))]:
                self.assertRaises(ValueError,app.read_log,log,pin(other),key)
            log.write_bytes(log.read_bytes()+b'\n')
            self.assertRaisesRegex(ValueError,'different route log',app.read_log,log,pin(cfg),key)


    def test_forward_the_second_request_for_every_mode(self):
        line = sample(1)
        for code in app.probe.CODES:
            for rule in app.FIRST:
                sent = []
                def ask(msg):
                    sent.append(msg)
                    return answer(msg,'false')
                response,ev = app.bridge(line,ask,rule,code)
                self.assertEqual(sent,[line])
                self.assertEqual(ev['calls'][0]['name'],app.SECOND)
                self.assertEqual(response,answer(line,'false'))

    def test_executable_identity(self):
        with TemporaryDirectory() as folder:
            peer = Path(folder).resolve()/'peer'
            peer.write_bytes(b'a')
            identity = pin(app.freeze('retry','direct',pin('model'),peer))
            peer.write_bytes(b'b')
            self.assertNotEqual(identity,pin(app.freeze('retry','direct',pin('model'),peer)))
            self.assertRaises(ValueError,app.freeze,'retry','direct','missing',peer)

    def test_reject_selftest_panel(self):
        f = Path(__file__).resolve().parent.parent/'codex-305-rua-live-camera'/'selftest.json'
        self.assertRaisesRegex(ValueError,'participant ledger',app.audit,f,pin('fixture'),None,None)


if __name__=='__main__':
    unittest.main()
