"""Build a deterministic ZIP from published receipts, not local raw sensor or action files."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from verify240 import PINS, SCRIPTS, digest, require, verify

HERE = Path(__file__).resolve().parent


def packed(obj):
    return (json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n').encode()


def rebuild(root):
    import card240
    for worker,tag in PINS.items():
        card = card240.audit(worker,export=root/worker)
        require(digest(card)==tag,'changed source card')
        (root/worker/'card.json').write_bytes(packed(card))
    for file in SCRIPTS:
        folder = HERE.parents[2]/'scripts' if file.startswith('vla_diag_') else HERE
        (root/file).write_bytes((folder/file).read_bytes().replace(b'\r\n',b'\n'))
    (root/'README.md').write_bytes((HERE/'portable.md').read_bytes().replace(b'\r\n',b'\n'))
    checks = {f.relative_to(root).as_posix():sha256(f.read_bytes()).hexdigest()
              for f in root.rglob('*') if f.is_file()}
    (root/'checksums.json').write_bytes(packed(checks))
    verify(root)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name in sorted(set(checks)|{'checksums.json'}):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644<<16
            z.writestr(info,(root/name).read_bytes())
    return buf.getvalue()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path,help='new filename; existing output is never replaced')
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        payload = rebuild(Path(tmp))
    with args.archive.open('xb') as output:
        output.write(payload)
    print('ZIP SHA256',sha256(payload).hexdigest(),len(payload),'bytes')
