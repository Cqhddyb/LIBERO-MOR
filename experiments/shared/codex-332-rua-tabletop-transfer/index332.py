"""Rebuild the 8B index from the organizer's frozen log, not submitted receipts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOG = 'experiments/shared/2026-12-31-codex-332-rua-tabletop-transfer.md'
BASE = 'c26e867cc8345604107996912736cdf4fe0ad0e2'
CLOSED = 'c13433f26858d828b91b7ce260b89eb1b5dc4ea2'
PARENT = '86565b1241432be2df9ad5756d0a6d3ca5da2020ac79ed1736eae5194dec10ff'
FILES = ('ledger.json.gz','receipt.json.gz','report.json','worker.json.gz')


def git(*args):
    return subprocess.check_output(['git','--no-replace-objects',*args],cwd=ROOT,timeout=45).decode()


def check(cond, label):
    if not cond:
        raise ValueError(label)


def pin(x):
    return sha256(json.dumps(x, allow_nan=False, sort_keys=True,separators=(',',':')).encode()).hexdigest()


def reconstruct():
    folder = (HERE/'receipts').relative_to(ROOT).as_posix()
    text = git('show',CLOSED+':'+LOG)
    history = git('log','--reverse','--format=%H','--name-only','--no-renames',BASE+'..'+CLOSED,'--',folder)
    names = [x for x in history.splitlines() if x]
    check(len(names)==200 and PARENT in text, 'incomplete or changed panel history')
    matches = re.findall(r'^.*?/receipts/8b-(\d\d)/report\.json\).*$',text,re.M)
    check(matches==[f'{i:02d}' for i in range(40)], 'missing, duplicated or unordered acceptance notes')
    entries = []
    for i in range(40):
        case = f'8b-{i:02d}'
        commit,*paths = names[i*5:i*5+5]
        check(re.fullmatch('[0-9a-f]{40}',commit) and paths==[f'{folder}/{case}/{n}' for n in FILES],case)
        line, = [s for s in text.splitlines() if f'/receipts/{case}/report.json)' in s]
        check('+'+line in git('diff',commit+'^',commit,'--',LOG).splitlines(), 'not committed at collection')
        hashes = re.findall('`([a-f0-9]{64})`',line)
        if i==0:
            parent,plan,_,_,receipt,report = hashes
            check(parent==PARENT and f'收据 `{receipt}`' in line,'first block binding')
        else:
            plan,report,receipt = hashes
            check(f'独立凭证 `{receipt}`' in line, 'unbound block')
        entries.append(dict(commit=commit,plan=plan,receipt=receipt,report=report))
    for key in entries[0]:
        check(len({e[key] for e in entries})==40,'duplicate '+key)
    index = dict(schema='transfer-index-v1',participant='8B',parent=PARENT,
                 receipts=[e['receipt'] for e in entries])
    # Only compare the already sealed receipt list with public accounting reports.
    for i,e in enumerate(entries):
        row = json.loads((HERE/'receipts'/f'8b-{i:02d}'/'report.json').read_bytes())
        check(pin(row)==e['report'] and row['block']==i and row['parent']==PARENT and
              row['plan']==e['plan'] and row['participant']=='8B' and row['receipt']==index['receipts'][i]
              and row['positions']==16 and row['participant_score'] is None,'accounting receipt drift')
    return index,entries


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',type=Path,default=HERE/'index-8b.json')
    args=parser.parse_args()
    index,entries=reconstruct()
    check(pin(json.loads(args.verify.read_bytes()))==pin(index),'wrong published index')
    print('collection',pin(entries),'index',pin(index))
