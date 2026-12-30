"""Print all rotations in registered order. Never use a maximum as the panel result."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from audit296 import read, pin, require


def table(doc):
    yield '| Peer | View | Menu | Retry | Invalid | Both commands | Strict | Witness | Gain / loss | Rescues / 113 | Paired commands | Paired + witness | First selection: finish / rescue |'
    yield '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|'
    for peer in ('2B','8B'):
        views = doc['transfer'][peer]['card']['views']
        for age in ('fresh','reset'):
            for m, row in enumerate(views[age]['menus']):
                f,p = row['forced'],row['pairs']
                actual = row['selected_forward']['counts']
                require(row['rotation']==m and row['n']==584 and f['repair_only_witnessed']==113 and
                        f['witnessed']==280+f['gain_witnessed']-f['loss_witnessed'],'table inputs changed')
                vals = [peer,age,m,f['retry'],f['invalid'],f['action_ok'],f['strict'],f['witnessed'],
                        f"+{f['gain_witnessed']} / -{f['loss_witnessed']}",f['captured_witnessed'],
                        p['action_ok']['paired'],p['correct_witnessed']['paired'],
                        f"{actual['witnessed']} / {actual['captured_witnessed']}"]
                yield '| '+' | '.join(map(str,vals))+' |'


if __name__=='__main__':
    doc = read(HERE/'card.json')
    require(pin(doc)=='b253f53007fe4e65598fc235271ed746d78e3b26a8b1b680a2a06567babf2dbe','changed result')
    text = '\n'.join(table(doc))
    require(text in (HERE/'README.md').read_text(encoding='utf-8'),'table drift')
    print(text)
