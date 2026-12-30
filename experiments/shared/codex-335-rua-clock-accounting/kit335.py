"""Build or byte-verify the timing-only audit kit. Never extract or run a supplied ZIP."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import account335 as reader

SEAL = '2974ecb7cc4ecd57053cab61329c5f293e0b19f345af7863aff5fac82894e8da'
CARD = '84dcd35e3cf2f2b803e1446129b61f50e6216089d8635b4ff7096353a48f36fc'


def members():
    source = HERE.parent/'codex-332-rua-tabletop-transfer'/'receipts'
    index = reader.read(HERE/'index.json')
    reader.require(reader.pin(reader.inspect(source, index, SEAL)) == reader.pin(reader.read(HERE/'card.json'))
                   == CARD, 'changed reference')
    data = {}
    def add(name, path):
        reader.require(path.is_file() and not path.is_symlink() and name not in data, 'not a unique file')
        data[name] = path.read_bytes().replace(b'\r\n', b'\n')
    for name in ('account335.py', 'index.json', 'card.json', 'RUN.md'):
        add(name, HERE/name)
    for i in range(9):
        name = f'8b-{i:02d}/report.json'
        add('receipts/'+name, source/name)
    return data


def build():
    data = members()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode='w') as z:
        for name, raw in sorted(data.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, raw)
    # Recreate just the allowlisted bytes from this checkout. Test isolation and fail-closed behavior.
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, raw in data.items():
            path = base/name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(raw)
        args = [sys.executable, '-B', '-I', '-S', 'account335.py', 'receipts', '--index', 'index.json',
                '--seal', SEAL, '--verify', 'card.json']
        actual = subprocess.check_output(args, cwd=tmp, timeout=20)
        reader.require(reader.pin(json.loads(actual)) == CARD, 'wrong independent card')
        (base/'receipts/8b-03/report.json').write_bytes(data['receipts/8b-04/report.json'])
        bad = subprocess.run(args, cwd=tmp, capture_output=True, timeout=20)
        reader.require(bad.returncode and b'unexpected block' in bad.stderr, 'misplaced report accepted')
    return buf.getvalue()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('path', type=Path)
    cli.add_argument('--verify', action='store_true')
    args = cli.parse_args()
    archive = build()
    if args.verify:
        reader.require(args.path.is_file() and not args.path.is_symlink() and args.path.stat().st_size == len(archive)
                       and args.path.read_bytes() == archive, 'not this release')
    else:
        with args.path.open('xb') as out:
            out.write(archive)
    print(len(archive), sha256(archive).hexdigest())


if __name__ == '__main__':
    main()
