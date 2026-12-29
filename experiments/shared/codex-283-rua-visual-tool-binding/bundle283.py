"""Build an allowlisted event replay and external router kit. No camera pixels or model files."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(HERE))
import tools283 as t


def parts():
    shared = HERE.parent
    src = {HERE:'exam283.py host283.py infer283.py snapshot.json gate.json dev.json.gz transfer.json.gz card.json tools283.py',
           shared/'codex-282-rua-square-swap':'audit282.py original.json.gz pilot.json.gz rest.json.gz card.json',
           shared/'codex-281-atlas-square-cameras':'audit281.py plan.json.gz pilot.json.gz rest.json.gz summary.json',
           shared/'codex-264-atlas-tabletop-sorting':'plan.json cpu.json.gz independent264.py',
           ROOT/'scripts':('vla_diag_rua_visual_tool.py vla_diag_rua_square_swap.py vla_diag_rua_jsonl.py '
                           'vla_diag_atlas.py vla_diag_atlas_destination_square.py vla_diag_atlas_table_sorting.py '
                           'vla_diag_atlas_two_bins.py')}
    start = '''import runpy
from pathlib import Path
runpy.run_path(str(Path(__file__).resolve().parent/'experiments/shared/codex-283-rua-visual-tool-binding/tools283.py'),run_name='__main__')
'''
    files = {'router.py':start.encode(),'README.md':(HERE/'portable.md').read_bytes(),
             'example283.py':(HERE/'example283.py').read_bytes()}
    for base,names in src.items():
        for name in names.split():
            path = base/name
            files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    return {k:b if k.endswith('.gz') else b.replace(b'\r\n',b'\n') for k,b in files.items()}


def build(target):
    expected = t.verify()
    files = parts()
    with ZipFile(target,'x') as z:
        for k,b in sorted(files.items()):
            info = ZipInfo(k)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,b)
    with TemporaryDirectory() as temp,ZipFile(target) as z:
        t.require(z.namelist()==sorted(files) and all(z.read(k)==b for k,b in files.items()),'invalid archive')
        z.extractall(temp)
        def call(*args):
            return subprocess.run([sys.executable,'-B','-I','-S','router.py',*args],cwd=temp,
                                  timeout=70,capture_output=True)
        r = call('verify')
        t.require(r.returncode==0 and r.stdout.strip()==t.dump(expected),'independent extraction failed')
        for phase,(plan,_) in t.exam.panels().items():
            r = call('images',phase)
            t.require(r.returncode==0 and r.stdout.strip()==t.dump(t.expected(plan)),'different images')
        altered = Path(temp)/HERE.relative_to(ROOT)/'dev.json.gz'
        log = t.exam.read(altered)
        log['calls'][0]['logits'][0] += 0.5
        import gzip
        altered.write_bytes(gzip.compress(t.dump(log)+b'\n',mtime=0))
        t.require(call('verify').returncode!=0,'accepted changed answer')
    data = target.read_bytes()
    meta = dict(files=len(files),bytes=len(data),sha256=t.sha(data),card=t.pin(expected))
    lock = HERE/'archive.json'
    if lock.exists():
        t.require(t.exam.read(lock)==meta,'different archive')
    return meta


if __name__=='__main__':
    print(t.dump(build(Path(sys.argv[1]))).decode())
