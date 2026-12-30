"""Process-level relay checks. Children know only synthetic byte strings and JSON."""
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch


# A nonuniform pair containing NUL, CR, LF and bytes above 127. Larger than an OS pipe.
IMAGES = bytes(range(256))*768 + bytes(reversed(range(256)))*768
RESPONSE = dict(chunk=[[.25,0,-.25,0,.125,-.125,-1]]*5,ms=1.5)


def check(ok):
    if not ok:
        raise RuntimeError('unexpected artificial packet')


def artificial(mode):
    src,dst = sys.stdin.buffer,sys.stdout.buffer
    if mode=='silent':
        time.sleep(60)
        return
    settings = json.loads(sys.argv[2])
    hello,header = settings['hello'],settings['header'].encode()
    if mode=='host':
        check(json.loads(src.readline())==hello)
    else:
        if mode=='wrong':
            hello['file_sha256'] = '0'*64
        dst.write(json.dumps(hello).encode()+b'\n')
        dst.flush()
    for n in (1,2,112,112):
        for i in range(n+1):
            line = b'{"op":"reset"}\n' if i==0 else header
            reply = dict(reset=True) if i==0 else RESPONSE
            if mode=='host':
                dst.write(line)
                if i:
                    for j in range(0,len(IMAGES),8123):
                        dst.write(IMAGES[j:j+8123])
                dst.flush()
                check(json.loads(src.readline())==reply)
            else:
                check(src.readline()==line and (i==0 or src.read(len(IMAGES))==IMAGES))
                if mode=='cut' and n==112 and i==1:
                    return
                dst.write(json.dumps(reply).encode()+b'\n')
                dst.flush()
    check(not src.read(1))
    if mode=='nonzero':
        sys.exit(19)


if __name__=='__main__' and len(sys.argv)>1 and sys.argv[1]=='fixture':
    del sys.argv[1]
    artificial(sys.argv[1])
    sys.exit(0)

sys.path.insert(0,str(Path(__file__).resolve().parent))
from relay302 import relay,protocol as link
import vla_diag_atlas_entry as entry


class Duplex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = entry.inventory('pilot')
        cls.plan = link.prepare(cls.roster,'pair')
        interface = dict(name='pi05-libero-JAX',wrist=True,uses_language=True,uses_proprio=False,
                         horizon=5,revision=cls.plan['identity']['policy'])
        hello = dict(interface=interface,file_sha256=cls.plan['identity']['adapter'])
        text = 'This is an artificial pipe check.'
        h = link.o.header(text)
        cls.config = json.dumps(dict(hello=hello,header=h.decode()))
        cls.block = link.block(RESPONSE)
        warm = dict(prompt=link.digest(text.encode()),commands=link.digest(cls.block),
                    rgb=[link.digest(IMAGES[:link.SIZE]),link.digest(IMAGES[link.SIZE:])])
        seq = []
        for n in (1,2,112,112):
            seq.append(None)
            for i in range(n):
                seq.append(dict(warm=warm,text=text) if n<3 else
                           dict(text=text,first=None if i else link.digest(h+IMAGES)))
        cls.synthetic = seq

    def drive(self, mode, timeout=40):
        # Keep stderr off both pipes. No checkpoint or remote executable is used.
        def spawn(role):
            return subprocess.Popen([sys.executable,'-I','-S','-B',str(Path(__file__).resolve()),
                                     'fixture',role,self.config],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL)
        peers = []
        try:
            for role in ('host',mode):
                peers.append(spawn(role))
            with patch.object(link,'sequence',return_value=self.synthetic):
                return relay(self.roster,self.plan,*peers,timeout=timeout)
        finally:
            for p in peers:
                if p.poll() is None:
                    p.kill()
                    p.wait()
                    self.fail('surviving transport')
                self.assertTrue(p.stdin.closed and p.stdout.closed)

    def test_complete(self):
        log = self.drive('worker')
        self.assertEqual(log['warm'],[link.digest(self.block)]*3)
        self.assertEqual([len(v['packets']) for v in log['trials']],[112]*2)
        self.assertEqual([v['actions'] for v in log['trials']],[link.digest(self.block*112)]*2)
        self.assertEqual([v['worker_ms'] for v in log['trials']],[[1.5]*112]*2)

    def test_expiration(self):
        with self.assertRaises(TimeoutError):
            self.drive('silent',.5)

    def test_incomplete_or_wrong(self):
        for mode in ('cut','wrong'):
            with self.assertRaises(ValueError):
                self.drive(mode)

    def test_nonzero_after_complete(self):
        with self.assertRaisesRegex(RuntimeError,'unclean'):
            self.drive('nonzero')


if __name__=='__main__':
    unittest.main()
