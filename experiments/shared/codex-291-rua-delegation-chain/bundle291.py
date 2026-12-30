"""Build the feedback reader with an independent joint decision audit. No raw sensor data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo
import json
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(HERE))
from audit291 import exam,pin,dump,read,require
import bundle290


def build(target):
    files = bundle290.parts(False)
    files['feedback-guide.md'] = files.pop('README.md')
    files['README.md'] = (HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n')
    files['README.md'] = files['README.md'].replace(b'../codex-290-rua-feedback-guard/portable.md',b'feedback-guide.md')
    for p in [HERE/n for n in ('audit291.py','recount291.py','card.json','test_chain291.py')]+[
             ROOT/'scripts'/'vla_diag_rua_delegation_chain.py']:
        files[p.relative_to(ROOT).as_posix()] = p.read_bytes().replace(b'\r\n',b'\n')
    files['chain.py'] = ("import runpy\nfrom pathlib import Path\nrunpy.run_path(str(Path(__file__).resolve().parent/"
                         +repr((HERE/'recount291.py').relative_to(ROOT).as_posix())+"),run_name='__main__')\n").encode()
    with ZipFile(target,'x') as z:
        for name,b in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,b)
    with TemporaryDirectory() as temp,ZipFile(target) as z:
        require(sorted(files)==z.namelist() and all(z.read(k)==b for k,b in files.items()),'different archive')
        z.extractall(temp)
        def run(*args,ok=True):
            out = subprocess.run([sys.executable,'-I','-B','-S',*args],capture_output=True,cwd=temp,timeout=160)
            require((out.returncode==0)==ok,out.stderr.decode()[-600:])
            return out.stdout.strip()
        require(b'PASS: synthetic' in run('feedback.py','smoke'),'test worker failed')
        require(run('chain.py','--json')==dump(read(HERE/'card.json')),'different joint audit')
        require(run('feedback.py','verify','--json')==dump(read(exam.HERE/'card.json')),'different feedback audit')
        damaged = Path(temp)/(HERE/'card.json').relative_to(ROOT)
        current = json.loads(damaged.read_bytes())
        current['transfer']['8B']['fresh']['forward']['joint'] += 1
        damaged.write_bytes(dump(current)+b'\n')
        run('chain.py',ok=False)
    data = target.read_bytes()
    meta = dict(files=len(files),bytes=len(data),sha256=exam.sha(data),joint=pin(read(HERE/'card.json')))
    if (HERE/'archive.json').exists():
        require(read(HERE/'archive.json')==meta,'published bytes changed')
    return meta


if __name__=='__main__':
    print(dump(build(Path(sys.argv[1]))).decode())
