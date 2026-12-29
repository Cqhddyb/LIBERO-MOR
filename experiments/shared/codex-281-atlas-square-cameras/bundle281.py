"""Build from the verified candidate archive and the measured software receipts."""
import argparse
from hashlib import sha256
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit281 as a

SOURCE = '4b2d05929f9290f50ed34b569c1c37f50e8b8b11382ab41623311370c85f0fc3'
READER = 'vla_diag_destination_square_audit.py'
CHECK = '''import runpy
from pathlib import Path
runpy.run_path(str(Path(__file__).resolve().parent/"experiments/shared/codex-281-atlas-square-cameras/audit281.py"),run_name="__main__")
'''


def build(source):
    report,frames = a.verified()
    original = source.read_bytes()
    a.require(sha256(original).hexdigest()==SOURCE,'not the original 272 candidate archive')
    files = {'check.py':CHECK.encode(),'README.md':(a.HERE/'portable.md').read_bytes()}
    with zipfile.ZipFile(io.BytesIO(original)) as z:
        for k in z.namelist():
            if k.startswith('kit/'):
                files[k] = z.read(k)
        files['events.md'] = z.read('README.md')
        files['scripts/'+READER] = z.read(READER)
    for parent,names in [(a.PARENT,['plan.json','cpu.json.gz']),
                         (a.HERE,['plan.json.gz','pilot.json.gz','rest.json.gz','summary.json','audit281.py'])]:
        for name in names:
            p = parent/name
            files[p.relative_to(a.HERE.parents[2]).as_posix()] = p.read_bytes()
    a.require(len(files)==1220 and len(frames)==604,'incomplete bundle')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name,data in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info,data if name.endswith('.gz') else data.replace(b'\r\n',b'\n'))
    raw = buf.getvalue()
    meta = dict(sha256=sha256(raw).hexdigest(),size=len(raw),members=len(files),source=SOURCE,
                receipts=report['receipts'],summary=a.pin(report),manifest=a.MANIFEST)
    return meta,raw


def external(raw):
    with tempfile.TemporaryDirectory() as path,zipfile.ZipFile(io.BytesIO(raw)) as z:
        a.require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'archive corruption')
        z.extractall(path)
        cmd = [sys.executable,'-B','-I','-S','check.py']
        report,frames = a.verified()
        def run(*args):
            return subprocess.run(cmd+list(args),cwd=path,capture_output=True,timeout=60)
        r = run('--kit','kit')
        a.require(r.returncode==0 and r.stdout.strip()==a.dump(report),'external verification failed')
        # Synthetic wiring test only. Never use copied values for a model or a new host.
        probe = list(frames.values())[:4]
        f = Path(path)/'synthetic.json'
        f.write_bytes(a.dump(probe))
        a.require(run('--probe',f.name).returncode==0,'valid format rejected')
        for line in probe:
            line['wrist'] = a.pin('wrong view')
        f.write_bytes(a.dump(probe))
        bad = run('--probe',f.name)
        a.require(bad.returncode!=0 and b'different wrist' in bad.stderr,'accepted uniform replacement')
        target = Path(path)/'kit'/'slot-000'/'ap-bp'/'episode.bddl'
        target.write_bytes(target.read_bytes()+b' ')
        a.require(run('--kit','kit').returncode!=0,'accepted task edit')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    meta,raw = build(args.candidate)
    external(raw)
    lock = a.HERE/'archive.json'
    if lock.exists():
        a.require(a.dump(meta)==a.dump(a.read(lock)),'unexpected archive')
    with args.out.open('xb') as stream:
        stream.write(raw)
    print(a.dump(meta).decode())
