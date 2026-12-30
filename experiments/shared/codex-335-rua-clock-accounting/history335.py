"""Reconstruct nine commitments from additions to the experiment log; never read a participant file."""
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from account335 import check_index, PARENTS, pin, require

LOG = 'experiments/shared/2026-12-31-codex-332-rua-tabletop-transfer.md'
COMMITS = (
    'd2b85193bd05dae45b00771fdc58b1b0b11b33c8',
    'a102e1e8b66312ca10a70d0f8a0a984600df315d',
    'fe2ddb6cd793bb501f2257210e690a7bff07a24e',
    '42db55af47b0fd2b70a5f3913b26b29127f22925',
    'dea4435681fdf4220b17d57b3064e50aaa5f5705',
    '857f4ee187dccb15137d688946bebc1fe471d36c',
    '0d0a0d0a9c0f2a5d60c9356746d51d0c787bac0d',
    '0f2f3eaea2b29b2c7faa670192ad8ca0fd70d3c5',
    '1ecf66624e3fc9bda1fc23a0105fe3e3dc147834',
)


def at(rev):
    return subprocess.check_output(['git', '--no-replace-objects', 'show', rev+':'+LOG],
                                   cwd=HERE, timeout=20)


def entry(i, added):
    suffix = f'codex-332-rua-tabletop-transfer/receipts/8b-{i:02d}/report.json'
    lines = [line for line in added.splitlines() if suffix in line]
    require(len(lines) == 1, 'no unique contemporaneous log entry')
    line = lines[0]
    def field(prefix):
        hits = re.findall(re.escape(prefix)+r' `([a-f0-9]{64})`', line)
        require(len(hits) == 1, 'no unique recorded commitment')
        return hits[0]
    return dict(block=i, plan=field('块'), receipt=field('独立凭证' if i else '收据'), report=field(suffix+')'))


def history():
    blocks = []
    for i, rev in enumerate(COMMITS):
        parent, current = at(rev+'^'), at(rev)
        require(current.startswith(parent), 'original log was not appended')
        blocks.append(entry(i, current[len(parent):].decode('utf8')))
    doc = dict(schema='rua-accounting-prefix-v1', participant='8B', parent=PARENTS['8B'], blocks=blocks)
    check_index(doc, pin(doc))
    return doc


if __name__ == '__main__':
    doc = history()
    print(json.dumps(doc, indent=2, sort_keys=True))
    print('accounting seal:', pin(doc), file=sys.stderr)
