"""Verify the extracted four-table kit before importing any of its readers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

ROOT = Path(__file__).resolve().parent
SOURCES = 'fe19d236d03b61413366bbadce350ab7dfd7425b299200cf71326f6a9522ee70'
SHARED = 'experiments/shared/'
SMALL = SHARED+'codex-329-rua-tabletop-small-peer'
LARGE = SHARED+'codex-330-rua-tabletop-paired-peers'
AUDIT = SHARED+'codex-328-rua-tabletop-audit'
EXTRAS = {'verify.py','README.md','sources.json'}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def unique(items):
    d = dict(items)
    require(len(d)==len(items),'duplicate JSON key')
    return d


def allowed(name):
    return name=='THIRD_PARTY_NOTICES.md' or bool(re.fullmatch(
        r'(?:scripts/vla_diag_[a-z0-9_]+\.py|experiments/shared/codex-[0-9]{3}-[a-z0-9-]+/'
        r'(?:pilot/)?[a-z0-9_-]+\.(?:py|json(?:\.gz)?|svg))',name))


def manifest(raw):
    require(sha(raw)==SOURCES,'unregistered source list')
    data = json.loads(raw,object_pairs_hook=unique)
    require(set(data)=={'commit','sha256'} and re.fullmatch('[0-9a-f]{40}',data['commit']),'bad source revision')
    files = data['sha256']
    require(type(files) is dict and 'THIRD_PARTY_NOTICES.md' in files and
            len({name.casefold() for name in files})==len(files),'bad file inventory')
    for name,digest in files.items():
        require(allowed(name) and re.fullmatch('[0-9a-f]{64}',digest),'invalid source entry: '+name)
    return files


def read(root, name, *, checkout=False):
    """Only named members; reject links/junctions even on intermediate directories."""
    p = root
    for part in name.split('/'):
        require(re.fullmatch('[a-zA-Z0-9_-][a-zA-Z0-9_.-]*',part) and not part.endswith('.'),'unsafe path')
        p = p/part
        info = p.lstat()
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info,'st_file_attributes',0) & 0x400,
                'link or reparse point: '+name)
    require(stat.S_ISREG(info.st_mode) and info.st_size<=16*1024**2,'invalid member: '+name)
    raw = p.read_bytes()
    return raw.replace(b'\r\n',b'\n') if checkout and not name.endswith('.gz') else raw


def check_tree(root):
    files = manifest(read(root,'sources.json'))
    expected = set(files)|EXTRAS
    dirs = {p.as_posix() for name in expected for p in Path(name).parents}
    for folder,subdirs,names in os.walk(root):
        here = Path(folder).relative_to(root)
        require(all((here/d).as_posix() in dirs for d in subdirs) and
                all((here/n).as_posix() in expected for n in names),'extract into a clean, dedicated folder')
    for name in sorted(expected):
        raw = read(root,name)
        if name in files:
            require(sha(raw)==files[name],'source mismatch: '+name)
    return len(files)


def pilots(public):
    sys.path.insert(0,str(ROOT/LARGE))
    import audit330 as big
    import peer320
    require(public.pin(peer320.identity())==public.t.EIGHT,'different dedicated enrollment')
    from pairs330 import compare
    from card330 import svg
    raw, seals, anchors, cards = [], [], [], []
    for mod,base in ((big.small,ROOT/SMALL),(big,ROOT/LARGE)):
        folder = base/'pilot'
        anchor = mod.gate(public.t.archive(base/'gate.json.gz'))
        trial = big.read(folder)
        seal = public.pin(trial[2])
        card = mod.report(*trial,seal,anchor)
        public.verify(card,folder/'card.json')
        raw.append(trial)
        seals.append(seal)
        anchors.append(anchor)
        cards.append(card)
    pair = compare(*raw,*seals,*anchors)
    public.verify(pair,ROOT/LARGE/'paired.json')
    require([pair[k]['joined'] for k in ('small','large')]==list(map(public.pin,cards)),'wrong participant cards')
    require(svg(pair)==(ROOT/LARGE/'paired.svg').read_bytes(),'different rendered comparison')
    print('Recorded CPU pilots | fixed skills | one object pair, four resets, NOT the remainder')
    for label,card in zip(pair['direction'],cards,strict=True):
        lines = list(public.describe_participant(card['participant']))
        print(label,*lines,sep='\n  ')
        print('  Separate worker receipts resolve service (ns, includes preprocessing):',
              card['calls']['service_within_exchange_ns'])
    for name,row in [('Strict',pair['position_pairs']['strict']),('Strict, required switch and both commands',
                   pair['same_instruction_required']['strict']['both_correct_and_completed'])]:
        print(f"{name} (2B -> 8B) | n={row['n']} both={row['both']} gain={row['gain']} "
              f"loss={row['loss']} neither={row['neither']}")
    print('Reported locations, 2B -> 8B (false=tray, true=basket):',pair['calls']['location']['matched_answers'])
    print('Second observation:',pair['calls']['second_to_basket']['partition'])
    print('Pair SHA-256:',public.pin(pair),'| paired.svg rebuilt and matched')


def main():
    require(sys.version_info>=(3,10),'use Python 3.10 or newer')
    sys.dont_write_bytecode = True
    n = check_tree(ROOT)
    sys.path.insert(0,str(ROOT/'scripts'))
    import vla_diag_rua_tabletop_audit as public
    if sys.argv[1:2]==['participant']:
        return public.main()  # Unchanged 328 parser. Inputs and saved output stay outside the kit.
    cli = argparse.ArgumentParser(description=__doc__,epilog='See participant --help for your own 322 pilot.')
    cli.add_argument('mode',nargs='?',choices=('all','controls','exercise','pilots','participant'),default='all')
    mode = cli.parse_args().mode
    print(f'{n} source and evidence files verified.')
    if mode in ('all','exercise'):
        print('Synthetic exchange (no model, no physics):',public.smoke.exercise())
    if mode in ('all','controls'):
        control = public.controls()
        public.verify(control,ROOT/AUDIT/'controls.json')
        print(*public.describe_controls(control),sep='\n')
        print('Controls SHA-256:',public.pin(control))
    if mode in ('all','pilots'):
        pilots(public)


if __name__=='__main__':
    main()
