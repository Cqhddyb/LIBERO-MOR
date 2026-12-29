"""Build and test a deterministic, public-only Python 3.10+ fixture outside the repository."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from independent269 import CARD, TREE, OLD, require


def archive():
    inputs = {'README.md': HERE / 'portable.md', 'check_feedback.py': HERE / 'check_feedback.py',
              'vla_diag_rua_feedback.py': HERE.parents[2] / 'scripts/vla_diag_rua_feedback.py'}
    for folder, names in ((HERE, ('independent269.py', 'card.json', 'plan.json.gz', 'pilot.json.gz', 'rest.json.gz')),
                          (TREE, ('freeze.json', 'leaves.json.gz')),
                          (OLD, ('groups.json.gz', 'q127-pilot.json', 'q7-pilot.json'))):
        for n in names:
            inputs[folder.name + '/' + n] = folder / n
    dest = io.BytesIO()
    with zipfile.ZipFile(dest, 'w') as z:
        for name, src in sorted(inputs.items()):
            require(src.is_file() and src == src.resolve(strict=True))
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            body = src.read_bytes()
            z.writestr(info, body if src.suffix == '.gz' else body.replace(b'\r\n', b'\n'))
    return dest.getvalue()


def test(blob):
    with tempfile.TemporaryDirectory() as d, zipfile.ZipFile(io.BytesIO(blob)) as z:
        require(z.testzip() is None and len(set(z.namelist())) == len(z.namelist()) == 13)
        z.extractall(d)
        base = Path(d)

        def call(*args, status=0):
            result = subprocess.run([sys.executable, '-B', '-I', '-S', *args], cwd=base,
                                    capture_output=True, timeout=30)
            require(result.returncode == status and (not status or not result.stdout))
            return result.stdout.decode().strip()

        ref = HERE.name + '/independent269.py'
        require(call(ref).endswith(CARD))
        roster = base / 'ids.json'
        roster.write_text('["a","b","c"]')
        stamp = call('check_feedback.py', 'freeze', 'ids.json')
        cmd = ('check_feedback.py', 'compare', 'ids.json', 'outcomes.json', '--pin', stamp)
        doc = (base / 'README.md').read_text(encoding='utf8').split('```json\n')[1].split('\n```')[0]
        (base / 'outcomes.json').write_text(doc)
        score = json.loads(call(*cmd))
        require(score['restored'] == score['gained_only_with_feedback'] == score['lost_only_with_feedback'] == 1)
        call(*cmd[:-1], '0' * 64, status=2)
        roster.write_text('["c","b","a"]')
        call(*cmd, status=2)
        roster.write_text('["a","b","c"]')
        (base / 'outcomes.json').write_text('{"a":false,"a":true}')
        call(*cmd, status=2)
        with (base / HERE.name / 'card.json').open('ab') as f:
            f.write(b' ')
        call(ref, status=1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path)
    target = parser.parse_args().target
    data = archive()
    test(data)
    with target.open('xb') as stream:
        stream.write(data)
    print(len(data), hashlib.sha256(data).hexdigest())
