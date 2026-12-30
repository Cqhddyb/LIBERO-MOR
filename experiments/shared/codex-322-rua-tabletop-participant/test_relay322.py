import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import relay322 as relay


class Transport(unittest.TestCase):
    def test_binary_identity(self):
        requests = (b'a'*529999+b'\n')*2+b'last\n'
        responses = b'same\nsame\nINVALID\n'
        sink = io.BytesIO()
        outgoing = io.BytesIO()
        n = relay.copy_pairs(io.BytesIO(requests),sink,outgoing,io.BytesIO(responses))
        self.assertEqual(n,3)
        self.assertEqual(outgoing.getvalue(),requests)
        self.assertEqual(sink.getvalue(),responses)

    def test_invalid_streams(self):
        for q,a in ((b'',b''),(b'q\n',b''),(b'q',b'x\n'),(b'q\n',b'x'),(b'x'*530000+b'\n',b'x\n'),
                    (b'q\n',b'x'*4096+b'\n'),(b'q\n'*49,b'x\n'*49)):
            self.assertRaises(ValueError,relay.copy_pairs,io.BytesIO(q),io.BytesIO(),io.BytesIO(),io.BytesIO(a))

    def test_one_connection_and_peer_exit(self):
        import socket
        import subprocess
        from concurrent.futures import ThreadPoolExecutor
        for tail in ('',"print('extra')",'raise SystemExit(2)'):
            with socket.socket() as sock, ThreadPoolExecutor(1) as pool:
                # Loopback used only in this test; the packaged relay requires a private Unix socket.
                sock.bind(('127.0.0.1',0))
                addr = sock.getsockname()
                sock.listen(1)
                sock.settimeout(5)
                program = 'import sys\nfor r in sys.stdin.buffer: sys.stdout.buffer.write(r);sys.stdout.flush()\n'+tail
                with subprocess.Popen([sys.executable,'-B','-I','-S','-c',program],stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE) as proc:
                    result = pool.submit(relay.serve,sock,proc)
                    with socket.create_connection(addr,timeout=5) as client:
                        client.sendall(b'one\ntwo\n')
                        client.shutdown(socket.SHUT_WR)
                        with client.makefile('rb') as reader:
                            self.assertEqual(reader.read(),b'one\ntwo\n'+(b'' if tail else b'OK\n'))
                    if tail:
                        self.assertRaises(ValueError,result.result)
                    else:
                        self.assertEqual(result.result(),2)
                    self.assertEqual(sock.fileno(),-1)


if __name__=='__main__':
    unittest.main()
