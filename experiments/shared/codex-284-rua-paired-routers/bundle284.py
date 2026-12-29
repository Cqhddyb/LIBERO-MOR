"""Build the combined reader without checkpoints, images, action tapes or private configuration."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(HERE))
import verify284 as check
from verify284 import e
import bundle285 as base


def build(target):
    result = check.verify()
    files = base.parts()
    files['physical-guide.md'] = files.pop('README.md')
    files['README.md'] = (HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n')
    src = {HERE:'exam284.py panel284.py verify284.py gate.json dev.json.gz transfer.json.gz card.json panel.json',
           HERE.parent/'codex-030-benchmark-execution':'router8_pin.json',
           HERE.parent/'codex-287-rua-view-control':'exam287.py recount287.py gate.json dev.json.gz transfer.json.gz card.json',
           ROOT/'scripts':'vla_diag_rua_paired_tools.py vla_diag_rua_view_control.py'}
    for folder,names in src.items():
        for name in names.split():
            p = folder/name
            data = p.read_bytes()
            files[p.relative_to(ROOT).as_posix()] = data if name.endswith('.gz') else data.replace(b'\r\n',b'\n')
    for short,p in [('verify',HERE/'verify284.py'),('joint',HERE/'panel284.py'),('paired',HERE/'exam284.py'),
                    ('views',HERE.parent/'codex-287-rua-view-control'/'exam287.py')]:
        files[short+'.py'] = ("import runpy\nfrom pathlib import Path\nrunpy.run_path(str(Path(__file__).resolve().parent/"
                             +repr(p.relative_to(ROOT).as_posix())+"),run_name='__main__')\n").encode()
    with ZipFile(target,'x') as z:
        for k,b in sorted(files.items()):
            info = ZipInfo(k)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,b)
    with TemporaryDirectory() as temp,ZipFile(target) as z:
        e.require(z.namelist()==sorted(files) and all(z.read(k)==b for k,b in files.items()),'archive drift')
        z.extractall(temp)
        def call():
            return subprocess.run([sys.executable,'-B','-I','-S','verify.py','--json'],cwd=temp,
                                  timeout=140,capture_output=True)
        r = call()
        e.require(r.returncode==0 and r.stdout.strip()==e.dump(result),'independent extraction failed')
        damaged = Path(temp)/HERE.relative_to(ROOT)/'dev.json.gz'
        doc = e.read(damaged)
        doc['calls'][0]['token_digest'] = e.pin('other tokens')
        doc['host'][0]['answer'] = e.pin(doc['calls'][0])
        import gzip
        damaged.write_bytes(gzip.compress(e.dump(doc)+b'\n',mtime=0))
        e.require(call().returncode!=0,'accepted different model inputs')
    data = target.read_bytes()
    meta = dict(files=len(files),bytes=len(data),sha256=e.sha(data),report=e.pin(result))
    if (HERE/'archive.json').is_file():
        e.require(e.read(HERE/'archive.json')==meta,'package bytes changed')
    return meta


if __name__=='__main__':
    print(e.dump(build(Path(sys.argv[1]))).decode())
