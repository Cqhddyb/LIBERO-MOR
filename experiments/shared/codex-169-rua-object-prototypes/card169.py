"""Check the locked RGB examples and recompute every projected label, optionally from raw pixels."""
import argparse
from pathlib import Path

import probe169 as p
from probe169 import HERE, encode, need, skill, tree

PLAN='79053eb12b0d1c95b6c4f7b6e297c4c3feadd8a2a3599190ab94c7032bb7c98b'
PILOT='3d51c9fe8de0b1184a1b0b0e274dde664ee02524399c1343784c4212125d259a'
REST='243efac747eeee0dc4876d471fad748e02973ea67ed98c3e67ded983578d5ecb'


def checked(archives=None):
    images=p.source.session.images(archives) if archives else None
    doc=p.frozen(PLAN,images)
    a,b=[skill.read(HERE/name) for name in ('pilot.json','rest.json')]
    need(p.check(a,doc,images=images)==PILOT and p.check(b,doc,PILOT,images)==REST,'changed distances')
    result=p.build(doc,a,b)
    need(encode(result)==encode(skill.read(HERE/'card.json')),'wrong projections')
    return result


def display(result):
    print('169 | four labelled practice images per query, not a zero-example agent')
    for labels,views in result['views'].items():
        for view,item in views.items():
            for split in p.SPLITS:
                r=item[split]
                print(labels,view,split,'single',tree.fmt(r['correct']),'both objects',tree.fmt(r['pairs']),
                      'ties',r['ties'],'joint projection',tree.fmt(r['projection']),'gray',tree.fmt(r['gray']))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--images',nargs=2,type=Path,metavar=('LIVING_ZIP','MAIN_PACKETS'))
    display(checked(ap.parse_args().images))
