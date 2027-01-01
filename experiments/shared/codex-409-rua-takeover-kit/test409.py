"""Synthetic complete branch, identity, budget and non-retry controls only."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import takeover as t
from takeover import q, enc, sha, pin, SIZE


def fixture():
    def result(ok):
        return dict(strict=ok,opposite=False,low_impact=ok,ever_lost=False,lost_at_end=False,protected=False)
    rows,probes,cache = [],{},{}
    for i in range(4):
        k = pin(i)
        side = i//2
        text = 'push '+str(side)
        rgb = tuple(bytes([i+v])*SIZE for v in range(3))
        cache[k] = rgb
        images = list(map(sha,rgb))
        obs = dict(dx_um=100 if i%2 else 24000,packets=[pin(side),k],images=images)
        rows.append(dict(pair='X',side=side,instruction=text,condition=q.CONDITIONS[i%2],
                         observation=obs,keep=result(not i%2),retry=result(i==1)))
        for v in q.VIEWS:
            for m in q.MAPS:
                h = enc(dict(prompt=q.prompt(text,v,m,obs['dx_um']),frames=images))+b'\n'
                probes[sha(h)] = sha(h+b''.join(rgb))
    keys = sorted(probes,key=lambda h:pin([q.VERSION,h]))
    return dict(version=q.VERSION,plan=pin('plan'),archived=pin('example'),example=pin('example ledger'),answers=pin('answer set'),
                rows=rows,packets=[probes[k] for k in keys]),cache


class TestKit(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.panel,self.cache = fixture()
        self.actor = pin('own')
        self.anchor = pin(self.panel)
        self.res = t.register(self.panel,self.anchor,self.actor)
        self.args = (self.panel,self.anchor,self.actor,pin(self.res),self.root)
        self.calls = []
        self.reads = []

    def images(self,key):
        self.reads.append(key)
        return self.cache[key]

    def reply(self,packet,seconds):
        self.assertEqual(seconds,120)
        header,body = packet.split(b'\n',1)
        self.assertEqual(set(t.json.loads(header)),{'prompt','frames'})
        self.assertEqual(len(body),3*SIZE)
        self.calls.append(sha(packet))
        return b'{"feedback":false}\n'

    def test_cache_and_identity(self):
        ledger,seal = t.run(*self.args,self.images,self.reply)
        self.assertEqual(len(set(self.calls)),16)
        self.assertEqual(len(self.reads),4)
        data = t.read(ledger)
        report = t.score(self.panel,self.anchor,data,self.actor,seal,pin(self.res))
        card = report['card']
        view = t.html(report)
        self.assertNotIn('<script',view)
        self.assertIn(self.actor,view)
        self.assertEqual(view.count('<tr>'),10)
        self.assertEqual(card['views']['rgb']['fixed_false'],4)
        for key in ('packet','value','wait_ns'):
            corrupt = deepcopy(data)
            corrupt['records'][0][key] = {'packet':corrupt['records'][1]['packet'],'value':0,'wait_ns':t.LIMIT}[key]
            with self.assertRaises(ValueError):
                t.score(self.panel,self.anchor,corrupt,self.actor,pin(corrupt),pin(self.res))
        data['records'].pop()
        with self.assertRaises(ValueError):
            t.score(self.panel,self.anchor,data,self.actor,pin(data),pin(self.res))
        with self.assertRaises(FileExistsError):
            t.run(*self.args,self.images,self.reply)
        self.assertEqual(len(self.calls),16)

    def test_bad_pixels_before_first_call(self):
        self.cache[list(self.cache)[-1]] = (bytes(SIZE),)*3
        with self.assertRaises(ValueError):
            t.run(*self.args,self.images,self.reply)
        self.assertFalse(self.calls)

    def test_no_retry(self):
        with self.assertRaises(ValueError):
            t.run(*self.args,self.images,lambda *_:b'{"feedback":0}')
        with self.assertRaises(FileExistsError):
            t.run(*self.args,self.images,self.reply)
        self.assertEqual(len(list(self.root.rglob('issued.json'))),1)
        self.assertFalse(list(self.root.rglob('ledger.json')))

    def test_timeout_spent(self):
        ticks = iter([0,t.LIMIT])
        with self.assertRaises(ValueError):
            t.run(*self.args,self.images,self.reply,lambda:next(ticks))
        self.assertEqual(len(self.calls),1)
        self.assertFalse(list(self.root.rglob('ledger.json')))

    def test_wrong_identity(self):
        for who in ['x',self.panel['archived']]:
            with self.assertRaises(ValueError):
                t.register(self.panel,self.anchor,who)
        self.panel['rows'].pop()
        with self.assertRaises(ValueError):
            t.cases(self.panel,self.anchor)
        with self.assertRaises(ValueError):
            t.cases(self.panel,pin(self.panel))


if __name__=='__main__':
    unittest.main()
