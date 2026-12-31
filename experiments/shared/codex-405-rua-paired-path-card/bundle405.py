"""Rebuild the read-only audit example using the independently pinned 402 source kit."""
import argparse
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import vla_diag_rua_pair_paths as paths
from vla_diag_pair_host import catalog, need, sha


def build(source):
    card = paths.example(catalog(source))
    files = paths.outputs(card)
    for name,b in files.items():
        need((HERE/'example'/name).read_bytes().replace(b'\r\n',b'\n')==b,'wrong published report')
    for phase in ('pilot','rest'):
        name = phase+'.json.gz'
        files[name] = (HERE.parent/'codex-404-rua-crossed-reference-parity'/name).read_bytes()
    for name in ('vla_diag_pair_host.py','vla_diag_rua_pair_paths.py'):
        files['kit/'+name] = (SCRIPTS/name).read_bytes().replace(b'\r\n',b'\n')
    raw = source.read_bytes()
    need(sha(raw)==paths.host.ARCHIVE,'changed embedded kit')
    with ZipFile(BytesIO(raw)) as z:
        for name in z.namelist():
            if name=='catalog.json' or name.endswith('.py'):
                files['kit/'+name] = z.read(name)
    files['verify.py'] = (HERE/'offline405.py').read_bytes().replace(b'\r\n',b'\n')
    files['README.txt'] = (HERE/'offline405.txt').read_bytes().replace(b'\r\n',b'\n')
    buf = BytesIO()
    with ZipFile(buf,'w') as z:
        for name,b in sorted(files.items()):
            item = ZipInfo(name)
            item.create_system,item.external_attr = 3,0o100644<<16
            z.writestr(item,b)
    return buf.getvalue()


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source402',type=Path)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument('--build',type=Path)
    group.add_argument('--verify',type=Path)
    a = cli.parse_args()
    raw = build(a.source402)
    # Never execute the user-supplied ZIP. Only exercise the newly built trusted bytes.
    with TemporaryDirectory() as tmp,ZipFile(BytesIO(raw)) as z:
        need(z.testzip() is None and all((Path(tmp)/n).resolve().is_relative_to(Path(tmp).resolve())
             for n in z.namelist()),'bad archive')
        z.extractall(tmp)
        subprocess.run([sys.executable,'-I','-B','-S','verify.py'],cwd=tmp,timeout=90,check=True)
    if a.build:
        with a.build.open('xb') as f:
            f.write(raw)
    else:
        need(a.verify.read_bytes()==raw,'changed example ZIP')
    print(sha(raw),len(raw),'bytes')
