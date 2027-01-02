"""Recount closed primary evidence. No inference or simulation."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-482-atlas-instruction-specificity'))
from archive482 import source, subset, PROFILES
import vla_diag_atlas_object_roles as roles
from vla_diag_atlas_outcomes import pin, read, encode, require


def rebuild():
    design,log = source.inputs()
    card = roles.score(design,source.PLAN,log,source.EVENTS,source.singles(),profile_starts=subset())
    require(card['excluded_joint']==674 and all(v['full']['directions']==820 and v['full']['edges']==410
            and v['full']['starts']==205 and len(v['surfaces'])==6 and v['profiles']['starts']==153
            for v in card['peers'].values()), 'wrong panel')
    return dict(card,profile_roster=PROFILES)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write',action='store_true')
    doc = rebuild()
    out = HERE/'card.json'
    if cli.parse_args().write:
        with out.open('xb') as f:
            f.write(encode(doc)+b'\n')
    require(encode(doc)==encode(read(out)),'published summary changed')
    roles.display(doc)
