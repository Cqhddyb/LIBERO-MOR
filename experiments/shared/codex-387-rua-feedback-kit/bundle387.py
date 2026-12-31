"""Build or byte-check the deterministic offline feedback kit from named public artifacts."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_STORED

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import verify as v


def sources():
    raw = v.member(HERE, 'sources.json', checkout=True)
    inventory = v.inventory(raw)
    data = {'verify.py': v.member(HERE, 'verify.py', checkout=True)}
    for name, pin in inventory.items():
        base = HERE if name in v.PAGES or name == 'sources.json' else REPO
        source = {'README.md': 'portable.md', 'index.html': 'index.html.in'}.get(name, name)
        data[name] = v.member(base, source, checkout=True)
        v.need(v.digest(data[name]) == pin, 'different checkout bytes: '+name)
    links = re.findall(r'href="([^"]+)"', data['index.html'].decode('utf8'))
    v.need(len(set(links)) == len(links) == 7 and set(links) <= data.keys(), 'missing or external links')
    return data


def pack(data):
    buf = BytesIO()
    with ZipFile(buf, 'w', compression=ZIP_STORED) as out:
        for name, blob in sorted(data.items()):
            item = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            out.writestr(item, blob)
    return buf.getvalue()


def run(root, *args, ok=True):
    p = subprocess.run([sys.executable, '-B', '-I', '-S', str(root/'verify.py'), *args],
                       cwd=root.parent, timeout=150, capture_output=True)
    v.need((p.returncode == 0) == ok, 'unexpected verifier status '+p.stderr.decode(errors='replace')[-1000:])
    return (p.stdout if ok else p.stderr).decode(errors='replace')


def build(path, compare):
    data = sources()
    blob = pack(data)
    result = dict(sha256=v.digest(blob), bytes=len(blob), files=len(data), sources=v.SOURCES)
    registered = HERE/'archive.json'
    if registered.exists():
        v.need(result == json.loads(v.member(HERE, 'archive.json')), 'release changed')
    if compare:
        info = v.checked(path)
        v.need(path.is_file() and info.st_size == len(blob) and blob == path.read_bytes(), 'different archive')
    else:
        v.need(not path.exists() and not path.is_symlink(), 'output exists')
    # Only extract the bytes just rebuilt from the allowlist. Never extract a supplied ZIP.
    with TemporaryDirectory() as work, ZipFile(BytesIO(blob)) as z:
        root = Path(work)/'offline review'
        v.need(z.namelist() == sorted(data) and all(z.read(k) == b for k, b in data.items()), 'member drift')
        z.extractall(root)
        text = run(root)
        v.need('Verified three reports.' in text, 'missing verification')
        print(text.replace('\r\n', '\n'), end='')
    if not compare:
        with path.open('xb') as out:
            out.write(blob)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--verify', action='store_true', help='compare a supplied ZIP against the local rebuild')
    args = parser.parse_args()
    print(json.dumps(build(args.archive, args.verify), sort_keys=True))
