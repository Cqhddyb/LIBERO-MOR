"""Check both sealed live panels and the exceptional cases. Standard library only."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import recount300 as v
import score300 as s

PINS = {
    'dev': ('3c9b0470a60b6895871647b6d8888cff8098a6cc4decb28d3eed8f9517da892c',
            'dc9c6ec6e4944636842ac19276dfe59447ac498e3e01af8816eaca5aa86572c5'),
    'transfer': ('b37f035164a350fdd2366018b4e90e8e613dbe4d235945f0043fbeac67908276',
                 'c6ec27a6501a71a0ca97b7b428dc9f628b5fe73759b820b5d490f7b4ed391578'),
}


def verify(phase):
    rows,peer,ctrl = v.inputs(phase)
    second = v.recount(phase,rows,peer,ctrl)
    first = s.report(phase)
    v.compare(second,first)
    import json
    published = json.loads((HERE/(phase+'-card.json')).read_bytes())
    v.check((v.pin(first),v.pin(second))==PINS[phase] and v.pin(published)==v.pin(first),'changed card')
    if phase=='transfer':
        partial, = [r for r in rows if r['receipt']['arm'] is None]
        tie, = [x for x in peer['calls'] if x['answer']=='INVALID']
        v.check(partial['index']==267 and partial['replay']['ticks']==560 and tie['logits']==[53.25,53.25]
                and partial['receipt']['decisions'][1]['question']==tie['question'],'different tie')
        i, = [i for i,row in enumerate(rows) if (outcome:=row['receipt']['outcome']) and
              outcome['strict']!=outcome['low_impact']]
        source, = [r for r in ctrl[4*(i//2):4*(i//2)+4] if r['replay']==rows[i]['physical']]
        other, = source['physical']['streams']['collateral']['by_body'].values()
        v.check(rows[i]['index']==468 and other['contact_ticks']==0 and 11.64<other['max_mm']<11.65,
                'collateral exception')
    return v.pin(first)


if __name__=='__main__':
    for phase in PINS:
        print(phase,verify(phase))
