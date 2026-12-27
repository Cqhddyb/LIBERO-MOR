"""Recompute the supplied-state opportunity set, never an agent score."""
import gzip
import json

from bank163 import HERE, encode, need, recount, sha, skill

PILOT = '0ba2a0b6ac3e027ccb415971a9c9418774085788e4bf4df45ee41a27c5e230d7'
RECEIPTS = '4a931c624a48f589614e4ea718cd78554e2753be0f9d77007046599524ecf7c4'
CARD = '4897ceae338f3a43cccb4b17340ec1f1b4725c938652ee083edc747b2e7b242d'


def archived():
    pilot = skill.read(HERE/'pilot.json')
    raw = gzip.decompress((HERE/'remaining.json.gz').read_bytes())
    rest = json.loads(raw)
    docs = [pilot,*rest]
    need(encode(rest)+b'\n'==raw and sha(encode(pilot))==PILOT and sha(encode(docs))==RECEIPTS, 'changed windows')
    result = recount(docs)
    need(sha(encode(result))==CARD and encode(result)==encode(skill.read(HERE/'card.json')),'different opportunity set')
    return result


if __name__=='__main__':
    card = archived()
    for split in ('dev','transfer'):
        print(split,card[split])
