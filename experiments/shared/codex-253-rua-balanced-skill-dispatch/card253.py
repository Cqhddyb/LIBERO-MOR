"""Verified paired selectors. Strictly an offline exam, not a fresh policy execution."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import seal253 as receipts
from seal253 import HERE,PAST,large,paired,digest,encode,need,read,save
import vla_diag_rua_binding_card as assess

REST = '69cb5f375396a046dccbb241db8dc36eee4aadaa54e5cf235c0c89518d65345f'
PINS = {'answers.json.gz':'ec0f9cedf1155e0db0ef70a2379f3e6558b34a1f5fefd5df6e81e10c1056ab54',
        'selection.json':'59dfb89f2136e9518c493aa022def2fb199aaf15b26f9bf4aa6a4964450d087c',
        'dual2.json.gz':'40f4bc2c63524e287396fca9859dfa0a6857bbb45b8e9a604af1c01cb90dfcd9',
        'dual8.json.gz':'f1a99386defd068349ddd06e8d14e44246091dac23dd8fea2e10b674c69cf0dd'}


def build():
    need(receipts.publish(REST)['pins']==PINS,'a decision or input has changed')
    e = large.e
    manifest = read(PAST/'schedule.json')
    small = (receipts.MODEL, read(HERE/'answers.json.gz'), read(HERE/'selection.json'), PINS['selection.json'],
             read(HERE/'dual2.json.gz'), PINS['dual2.json.gz'])
    old8 = (large.MODEL, read(PAST/'answers.json.gz'), read(PAST/'selection.json'), receipts.LOCK_8,
            read(HERE/'dual8.json.gz'), PINS['dual8.json.gz'])
    result = assess.score(read(e.PAST/'plan.json'),e.P,manifest,large.SCHEDULE,
                          read(e.PAST/'outcomes.json.gz'),e.E,small,old8)
    need(encode(result['workers']['new']['card'])==encode(read(PAST/'card.json')),'different 8B reference')
    return result


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    card = build()
    if ap.parse_args().write:
        save(HERE/'card.json',card)
    need(encode(card)==encode(read(HERE/'card.json')),'changed card')
    print('verified',digest(card))
