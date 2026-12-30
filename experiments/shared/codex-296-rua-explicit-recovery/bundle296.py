"""Build a portable standard-library hand-back demo and verify a clean extraction."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def build(target):
    files = [ROOT/'scripts'/('vla_diag_rua_'+name+'.py') for name in
             ('explicit_recovery','split_card','split_repair','jsonl')]
    files += [HERE/'example296.py',HERE/'test_live296.py',HERE/'portable.md',
              HERE.parent/'codex-283-rua-visual-tool-binding'/'example283.py']
    parts = {('README.md' if f.name=='portable.md' else f.name):f.read_bytes().replace(b'\r\n',b'\n') for f in files}
    with ZipFile(target,'x') as z:
        for k,b in sorted(parts.items()):
            item = ZipInfo(k)
            item.create_system = 3
            item.external_attr = 0o100644<<16
            z.writestr(item,b)
    with TemporaryDirectory() as tmp,ZipFile(target) as z:
        if z.namelist()!=sorted(parts) or any(z.read(k)!=v for k,v in parts.items()):
            raise ValueError('inconsistent archive')
        z.extractall(tmp)
        for program in ('example296.py','test_live296.py'):
            out = subprocess.run([sys.executable,'-B','-I','-S',program],cwd=tmp,timeout=60,
                                 capture_output=True,check=True)
            if b'PASS: synthetic' not in out.stdout:
                raise ValueError('missing external worker check')
    data = target.read_bytes()
    meta = dict(files=len(parts),bytes=len(data),sha256=sha256(data).hexdigest())
    if (HERE/'archive.json').is_file() and json.loads((HERE/'archive.json').read_bytes())!=meta:
        raise ValueError('different published bytes')
    return meta


if __name__=='__main__':
    print(json.dumps(build(Path(sys.argv[1])),sort_keys=True,separators=(',',':')))
