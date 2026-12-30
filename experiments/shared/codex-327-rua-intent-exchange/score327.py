"""Recount the 324 negative control and its same-budget alternatives. No new physical episodes."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-324-rua-text-baseline'))
import score324 as source
from score324 import need,pin,panel,ref,OP
import vla_diag_rua_intent_exchange as exchange

PARENT = '1391e948ae192fd90814925fa327ebf8b0e2d6aed0848382f7a1e14289425edc'


def build():
    checked = source.report()
    need(pin(checked)==PARENT==pin(panel.read(source.HERE/'transfer.json')),'changed precommitted baseline')
    q = source.f.target()
    choices = panel.read(source.HERE/'decisions.json.gz')
    bank = panel.read(panel.CONTROL/'rest.json.gz')
    need(pin(choices)==source.DECISIONS and pin(bank)==source.CONTROLS,'different controls or actions')
    records = source.bind(q,choices,ref.card.grid(bank))
    scenes = {}
    for row in bank:
        t = row['ticket']
        layout,surface,a,b = t['scene'].split('--')
        need(layout=='two-bins' and scenes.setdefault(t['slot'],(surface,(a,b)))==(surface,(a,b)),
             'changed surface or ordered object pair')
    rows = exchange.bind(records,scenes)
    result = exchange.report(rows,OP.METRICS)
    original = checked['groups']['all']
    need(len(scenes)==160 and len(rows)==640 and result['all']['retries']==original['retries']==154,
         'different denominator or budget')
    for metric,r in result['all']['outcomes'].items():
        old = original['outcomes'][metric]['rules']['text']
        for label,k in [('positions','positions'),('both','pairs')]:
            need(r[label]['original']==old[k]['passed'] and r[label]['n']==old[k]['n'],'source total changed')
            for surface,left in result['by_surface'].items():
                right = result['without_surface'][surface]
                for field in ('n','original','exchanged','gain','loss'):
                    need(left['outcomes'][metric][label][field]+right['outcomes'][metric][label][field]==
                         r[label][field],'inconsistent surface counts')
    return dict(schema='rua-paired-intent-exchange-v1',source=PARENT,physical=source.CONTROLS,model_calls=0,
                new_episodes=0,participant_score=None,**result)


if __name__=='__main__':
    need(sys.argv[1:] in (['write'],['verify']),'expected write or verify')
    doc = build()
    file = HERE/'exchange.json'
    if sys.argv[1]=='write':
        with file.open('x',encoding='utf8',newline='\n') as f:
            f.write(json.dumps(doc,sort_keys=True,indent=2,allow_nan=False)+'\n')
    need(pin(doc)==pin(panel.read(file)),'different recount')
    print(pin(doc))
    for k,g in [('all',doc['all']),*doc['by_surface'].items(),*doc['without_surface'].items()]:
        print(k,g['resets'],g['retries'],g['changed_positions'],[(s['positions']['original'],s['positions']['exchanged'])
              for s in g['outcomes'].values()])
    for m,r in doc['all']['outcomes'].items():
        for key,d in r.items():
            a = d['allocation']
            print(m,key,d['original'],d['exchanged'],d['gain'],d['loss'],
                  None if a is None else {k:v for k,v in a.items() if k!='histogram'})
