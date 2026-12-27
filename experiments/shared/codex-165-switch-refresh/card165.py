"""Recount aligned direction bits and seven-axis changes, not physical success."""
import gzip
import json

import design165 as x
from design165 import HERE, digest, encode, require, score

PILOT = 'd719ffa695bbf219637cd333415f11205a01bd9d8f831837772810d36d050005'
REST = 'da234d6fb707838d8afbd37f3f63381dbe37b155b997788416ee2a56bb7c4429'


def canonical(raw):
    doc=json.loads(raw)
    require(encode(doc)+b'\n'==raw,'noncanonical receipt')
    return doc


def checked():
    a=canonical((HERE/'pilot.json').read_bytes().replace(b'\r\n',b'\n'))
    b=canonical(gzip.decompress((HERE/'rest.json.gz').read_bytes()))
    require((digest(a),digest(b))==(PILOT,REST),'wrong source receipts')
    published=canonical((HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'))
    report=x.build(a,b)
    require(encode(report)==encode(published),'scores differ from archive')
    pairs=x.join(a,b)
    # The 24 adapted weight/demo pairs use just 12 demonstrations, each twice.
    ids=[(h,i) for h,i in pairs if h!=-1]
    require(len(ids)==24 and all(sum(i==j for h,i in ids)==2 for j in x.d.ids(-1)),
            'unmatched adaptations')
    adapted={k:score.summarize([pairs[index][k] for index in ids]) for k in x.EDGES}
    return report,adapted


def display(report,adapted):
    x.display(report)
    print('Offline command positions; not independent trials. No OOD score.')
    for label,group in [('base unique',report['base_unique']),('adapted pairs',adapted)]:
        for edge,data in group.items():
            print(label,edge,'windows',data['demos'])
            for key in ('first_four','last_three'):
                window=data[key]
                print(key,'of',window['positions'],'(positions, whole windows)',
                      {k:(v['correct'],v['complete']) for k,v in window['counts'].items()})
            window=data['last_three']
            print('switch to updated',window['changes']['switch_to_updated'],
                  'updated to stale',window['changes']['updated_to_stale'])
            print('stale: changed actions',data['changed'],'of',window['positions'],
                  'MAE by axis',*[f'{v:.6g}' for v in data['stale_mae']])


if __name__=='__main__':
    display(*checked())
