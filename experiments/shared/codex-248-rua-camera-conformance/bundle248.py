"""A new, deterministic ZIP with the two camera hosts, adapter check and published receipts only."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
GROUPS = {
    'scripts':'vla_diag_atlas_rua.py vla_diag_rua_hybrid.py vla_diag_rua_deadline.py '
              'vla_diag_rua_role_frames.py vla_diag_rua_camera_check.py',
    'experiments/shared/codex-022':'bridge_v2.py',
    'experiments/shared/codex-147-rua-camera-budget':'pilot.json pairs.json.gz',
    'experiments/shared/codex-247-rua-role-camera':'plan.json card247.py pilot.json pilot-card.json '
                                                  'transfer.json.gz transfer-card.json',
    'experiments/shared/codex-248-rua-camera-conformance':'counter248.py pilot.json transfer.json test_conformance.py'
}


def content(path):
    data = path.read_bytes()
    return data if path.suffix=='.gz' else data.replace(b'\r\n',b'\n')


def build():
    files = {f'{folder}/{name}':content(ROOT/folder/name) for folder,names in GROUPS.items() for name in names.split()}
    files['README.md'] = content(HERE/'portable.md')
    files['verify.py'] = content(HERE/'verify248.py')
    files['checksums.json'] = (json.dumps({k:sha256(v).hexdigest() for k,v in files.items()},sort_keys=True,
                                          separators=(',',':'))+'\n').encode()
    buffer = BytesIO()
    with zipfile.ZipFile(buffer,'w') as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,files[name])
    data = buffer.getvalue()
    with TemporaryDirectory() as tmp,zipfile.ZipFile(BytesIO(data)) as z:
        if z.testzip() or z.namelist()!=sorted(files):
            raise ValueError('incorrect archive')
        z.extractall(tmp)
        subprocess.run([sys.executable,'-B','-I','-S','verify.py'],cwd=tmp,check=True)
        subprocess.run([sys.executable,'-B','-I','verify.py','--synthetic'],cwd=tmp,check=True)
    return data


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,help='new filename; never overwrites')
    args = ap.parse_args()
    data = build()
    if args.out:
        with args.out.open('xb') as f:
            f.write(data)
    print('camera ZIP',sha256(data).hexdigest(),len(data),'bytes')
