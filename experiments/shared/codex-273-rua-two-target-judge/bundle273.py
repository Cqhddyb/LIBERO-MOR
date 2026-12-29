"""Build and exercise a deterministic, standard-library-only conformance kit."""
import argparse
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
from hashlib import sha256

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import card273 as card
import check_host
from card273 import need, encode, read


def build():
    doc,batches = card.checked()
    need(doc['challenges']==check_host.PINS,'unexpected public challenge')
    files = {k+'.json':encode(batch)+b'\n' for k,batch in batches.items()}
    files['README.md'] = (HERE/'portable.md').read_bytes()
    for script in [HERE/'check_host.py',HERE/'example_host.py',Path(card.judge.__file__),Path(card.judge.base.__file__)]:
        files[script.name] = script.read_bytes()
    data = io.BytesIO()
    with zipfile.ZipFile(data,'w') as archive:
        for name,raw in sorted(files.items()):
            entry = zipfile.ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry,raw.replace(b'\r\n',b'\n'))
    return data.getvalue()


def verify(blob):
    with tempfile.TemporaryDirectory() as temp,zipfile.ZipFile(io.BytesIO(blob)) as z:
        need(z.testzip() is None and len(z.namelist())==len(set(z.namelist()))==7,'package file mismatch')
        z.extractall(temp)
        root = Path(temp)
        def execute(*args,status=0):
            proc = subprocess.run([sys.executable,'-B','-I','-S',*args],cwd=temp,capture_output=True,timeout=40)
            need(proc.returncode==status,'unexpected standalone exit')
            return [json.loads(row) for row in proc.stdout.splitlines()]
        reports = execute('check_host.py')
        need([(r['panel'],r['cases'],r['ok']) for r in reports]==[('boundaries',15,True),('controls',700,True)],
             'host check failed')
        execute('example_host.py','boundaries.json','good.json')
        args = ('vla_diag_rua_pair_judge.py','boundaries.json','--pin',check_host.PINS['boundaries'],'--check')
        need(execute(*args,'good.json')[0]['ok'],'bad disconnected adapter')
        submission = read(root/'good.json')
        # Exchange one success with one failure. Total successes are identical.
        a,b = submission['results'][:2]
        need(a['strict'] is True and b['strict'] is False,'bad controls')
        a['strict'],b['strict'] = b['strict'],a['strict']
        (root/'swapped.json').write_bytes(encode(submission))
        report, = execute(*args,'swapped.json',status=2)
        need(report['mismatch']==dict(strict=2,synchronized=0,tolerant=0),'did not localize swapped verdicts')
        (root/'boundaries.json').write_bytes(b'{}')
        need(not execute('check_host.py',status=1),'modified challenge accepted')


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('out',type=Path,nargs='?')
    args = parser.parse_args()
    data = build()
    verify(data)
    if args.out:
        with args.out.open('xb') as f:
            f.write(data)
    print(len(data),sha256(data).hexdigest())
