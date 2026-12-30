"""A small audited feedback onboarding pack with three uniform response-channel controls."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(HERE))
from exam292 import dump,read,require,pin,sha,e
import bundle290


def build(target):
    files = bundle290.parts(True)
    files['own-guide.md'] = files.pop('README.md')
    files['README.md'] = (HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n')
    files['README.md'] = files['README.md'].replace(b'../codex-290-rua-feedback-guard/portable.md',b'own-guide.md')
    files['controls.py'] = ("import runpy\nfrom pathlib import Path\nrunpy.run_path(str(Path(__file__).resolve().parent/"
                            +repr((HERE/'exam292.py').relative_to(ROOT).as_posix())+"),run_name='__main__')\n").encode()
    for path in [HERE/k for k in ('exam292.py','test_controls292.py','2B.json.gz','8B.json.gz','card.json')]+[
                 ROOT/'scripts'/'vla_diag_rua_feedback_controls.py',e.HERE/'gate.json',e.prior.HERE/'gate.json']:
        b = path.read_bytes()
        files[path.relative_to(ROOT).as_posix()] = b if path.suffix=='.gz' else b.replace(b'\r\n',b'\n')
    with ZipFile(target,'x') as z:
        for k,b in sorted(files.items()):
            info = ZipInfo(k)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,b)
    with TemporaryDirectory() as tmp,ZipFile(target) as z:
        require(z.namelist()==sorted(files) and all(z.read(k)==b for k,b in files.items()),'unexpected files')
        z.extractall(tmp)
        def run(*args,ok=True):
            out = subprocess.run([sys.executable,'-B','-I','-S',*args],capture_output=True,cwd=tmp,timeout=120)
            require((out.returncode==0)==ok,out.stderr.decode()[-800:])
            return out.stdout.strip()
        require(b'PASS: synthetic' in run('feedback.py','smoke'),'failed local worker')
        require(run('controls.py','verify')==dump(read(HERE/'card.json')),'different results')
        profile = sha(files['example283.py'])
        seal = run('controls.py','run',profile,'stub',sys.executable,'-I','-B','-S','example283.py').decode()
        cmd = ['controls.py','grade',profile,'stub/answers.json']
        report = json.loads(run(*cmd,seal))
        require(len(report)==3 and all(v['correct']==16 and v['complete']==0 for v in report.values()),'fixture drift')
        run(*cmd,pin('changed'),ok=False)
    result = dict(bytes=target.stat().st_size,files=len(files),sha256=sha(target.read_bytes()),card=pin(read(HERE/'card.json')))
    if (HERE/'archive.json').is_file():
        require(read(HERE/'archive.json')==result,'different package')
    return result


if __name__=='__main__':
    print(dump(build(Path(sys.argv[1]))).decode())
