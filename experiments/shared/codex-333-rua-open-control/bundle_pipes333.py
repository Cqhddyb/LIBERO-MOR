"""Assemble or byte-check the two-process kit. Do not extract supplied ZIPs."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bundle333 import ROOT, HERE, DIR, FILES, need

# The published kit shipped this guide at the same path as the evolving online guide.
GUIDE = 'docs/vla_diag_rua_open_control.md'
MEMBERS = (*FILES, DIR+'/portable.md', DIR+'/open_worker333.py', DIR+'/open_pipes333.py',
           DIR+'/exercise333.py', DIR+'/test_pipes333.py', GUIDE)
INDEX = b'# RUA Open Control: two independent workers\n\n[Start here](docs/vla_diag_rua_open_control.md). Python 3.10+ with NumPy. Synthetic only.\n'


def assemble():
    output = BytesIO()
    with ZipFile(output, 'w') as z:
        for name in sorted((*MEMBERS,'README.md')):
            if name == 'README.md':
                data = INDEX
            else:
                path = HERE/'pipes_guide_v1.md' if name == GUIDE else ROOT/name
                need(path.resolve(strict=True) == path and path.is_file(), 'unsafe input')
                data = path.read_bytes().replace(b'\r\n', b'\n')
            entry = ZipInfo(name, (1980,1,1,0,0,0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data)
    return output.getvalue()


def build(path, verify):
    raw = assemble()
    info = dict(files=len(MEMBERS)+1, bytes=len(raw), sha256=sha256(raw).hexdigest())
    reference = HERE/'pipes_archive.json'
    if reference.exists():
        need(json.loads(reference.read_bytes()) == info, 'different build')
    if verify:
        need(path.is_file() and not path.is_symlink() and path.stat().st_size == len(raw) and
             path.read_bytes() == raw, 'different archive')
    with TemporaryDirectory() as tmp, ZipFile(BytesIO(raw)) as z:
        folder = Path(tmp)/'two roles'
        z.extractall(folder)  # Always our allowlisted build, never the external path.
        subprocess.run([sys.executable, '-B', '-I', '-m', 'unittest', 'discover', '-s', DIR],
                       cwd=folder, check=True, timeout=120)
    if not verify:
        with path.open('xb') as out:
            out.write(raw)
    return info


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive', type=Path)
    cli.add_argument('--verify', action='store_true')
    args = cli.parse_args()
    print(json.dumps(build(args.archive, args.verify), sort_keys=True))
