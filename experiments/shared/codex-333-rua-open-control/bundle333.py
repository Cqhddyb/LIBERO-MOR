"""Assemble or byte-check the portable Open Control exercise. No network, weights or assets."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DIR = HERE.relative_to(ROOT).as_posix()
CLI = 'scripts/vla_diag_rua_open_control.py'
FILES = (CLI, 'scripts/vla_diag_rua_deadline.py', 'scripts/vla_diag_rua_hybrid.py',
         'scripts/vla_diag_atlas_rua.py', 'experiments/shared/codex-022/bridge_v2.py',
         DIR+'/example333.py', DIR+'/test_open333.py', 'THIRD_PARTY_NOTICES.md')
PLAN = '4dd2539228e941010ca1c9df5521ea1bcd818f7d2144d0f035c3751d83317bba'
SEAL = '4f6c488784adb6cd0858da6257c82abf9bd27b187d36cd98b2891799705da8cb'


def need(ok, message):
    if not ok:
        raise ValueError(message)


def assemble():
    members = dict(zip(FILES, FILES))
    members['README.md'] = DIR+'/portable.md'
    output = BytesIO()
    with ZipFile(output, 'w') as z:
        for name, source in sorted(members.items()):
            path = ROOT/source
            need(path.resolve(strict=True) == path and path.is_file(), 'unsafe input')
            entry = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, path.read_bytes().replace(b'\r\n', b'\n'))
    return output.getvalue()


def smoke(raw):
    with TemporaryDirectory() as tmp, ZipFile(BytesIO(raw)) as z:
        root = Path(tmp)/'open control'
        z.extractall(root)  # Only a fresh allowlisted build, never an external ZIP.
        def run(*args):
            return subprocess.run([sys.executable, '-B', '-I', *args], cwd=root, timeout=60,
                                  check=True, capture_output=True).stdout
        run('-m', 'unittest', 'discover', '-s', DIR)
        result = json.loads(run(DIR+'/example333.py', '--out', 'fixture.json'))
        need(result['plan'] == PLAN and result['seal'] == SEAL and result['synthetic'], 'changed example')
        card = json.loads(run(CLI, 'fixture.json', '--plan', PLAN, '--seal', SEAL))
        need(card['score'] is None and not card['physical_replay_verified'] and
             card['comparisons']['hybrid__takeover'] == result['contrast'], 'reader drift')


def build(path, verify):
    raw = assemble()
    desc = dict(files=len(FILES)+1, bytes=len(raw), sha256=sha256(raw).hexdigest())
    reference = HERE/'archive.json'
    if reference.exists():
        need(json.loads(reference.read_bytes()) == desc, 'different release')
    if verify:
        need(not path.is_symlink() and path.is_file() and path.stat().st_size == len(raw)
             and path.read_bytes() == raw, 'different archive')
    smoke(raw)
    if not verify:
        with path.open('xb') as f:
            f.write(raw)
    return desc


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive', type=Path)
    cli.add_argument('--verify', action='store_true')
    args = cli.parse_args()
    print(json.dumps(build(args.archive, args.verify), sort_keys=True))
