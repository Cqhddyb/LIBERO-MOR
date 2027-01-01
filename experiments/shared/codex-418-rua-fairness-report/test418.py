"""Read-only comparisons and structural checks. No browser, network or simulator required."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import report418 as app


class Contents(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.current = []
        self.text = []

    def handle_starttag(self,name,attrs):
        self.tags.append(name)
        if name in ('script','link','object','iframe','embed','img','form','a','video','audio'):
            raise ValueError('not an offline document')
        if any(k.startswith('on') or k in ('src','href','srcset') for k,v in attrs):
            raise ValueError('active content')
        if name!='meta':
            self.current.append(name)

    def handle_endtag(self,name):
        if self.current.pop()!=name:
            raise ValueError('unbalanced tags')

    def handle_data(self,text):
        self.text.append(text)


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = app.collect(ARCHIVE)
        cls.raw,cls.binding = app.generate(cls.data)

    def test_published_page(self):
        app.check(self.raw,self.binding)
        self.assertEqual(app.generate(self.data),(self.raw,self.binding))
        self.assertEqual(self.binding['summary'],app.digest(self.data))
        with self.assertRaises(ValueError):
            app.check(self.raw+b' ',self.binding)
        with self.assertRaises(ValueError):
            app.check(self.raw,dict(self.binding,html='0'*64))

    def test_inert_and_standalone(self):
        inspection = Contents()
        text = self.raw.decode('utf8')
        inspection.feed(text)
        inspection.close()
        self.assertEqual(inspection.current,[])
        for tag,n in [('main',1),('section',4),('table',4),('h2',4),('h1',1),('tbody',4)]:
            self.assertEqual(inspection.tags.count(tag),n)
        for forbidden in ('@import','url(','https:','http:','file:','D:/','C:/','/data/','GPU-'):
            self.assertNotIn(forbidden.lower(),text.lower())
        for pin in app.PINS.values():
            self.assertEqual(text.count(pin),1)
        for word in ('正常时改坏','实际对齐','工作面','查表','模拟','锁步','不是持续推进'):
            self.assertIn(word,text)

    def test_controls_cannot_be_presented_as_rollouts(self):
        for key in ('missing','gray','crossed'):
            d = deepcopy(self.data)
            d['sensors']['outcomes']['modes'][key]['evidence']='in_loop'
            with self.assertRaises(ValueError):
                app.generate(d)
        d = deepcopy(self.data)
        d['sensors']['new_rollouts']=96
        with self.assertRaises(ValueError):
            app.page(d)

    def test_no_mixed_or_partial_results(self):
        for k in app.PINS:
            d = deepcopy(self.data)
            d[k]['report_sha256']='0'*64
            with self.assertRaises(ValueError):
                app.page(d)
            del d[k]
            with self.assertRaises(ValueError):
                app.page(d)
        d = deepcopy(self.data)
        d['transfer']['outcomes']['overall']['strict']+=1
        with self.assertRaises(ValueError):
            app.generate(d)

    def test_safe_numbers(self):
        self.assertEqual(app.fraction(None),'不适用')
        self.assertEqual(app.fraction([0,16]),'0/16')
        for pair in [(0,0),(3,2),(-1,4),(True,1)]:
            with self.assertRaises(ValueError):
                app.bar(*pair)
        with self.assertRaises(ValueError):
            app.table('bad',['a','b'],[('a',)])


if __name__=='__main__':
    ARCHIVE=Path(sys.argv.pop(1)) if len(sys.argv)>1 else None
    unittest.main()
