"""Synthetic interface fixtures. Not a physical result or training record."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-084-ood-exposure-provenance-gate')]
import vla_diag_target_pairs as gate
from vla_diag_target_pairs import digest


def demo():
    identity = dict(model='synthetic-test',weights=digest('fixture-weights'),stage='adaptation-only')
    ex = dict(source='kitchen',start='A',layout='right',template='pick',target='apple')
    training = dict(**identity,scope='sampled_action_targets',expected=3,complete=True,
                    samples=[dict(example=ex,count=3)])
    requests = [{**identity,**ex,'start':'B','id':key,'target':target,'ticks':280,'control_hz':20,'seed':42,
                 'geometry_sha256':digest('same-scene'),'condition_hidden':True}
                for key,target in (('left','apple'),('right','cup'))]
    pair = dict(id='target-switch',control='left',candidate='right',control_target='apple',candidate_target='cup')
    return dict(schema=gate.VERSION,training=training,requests=requests,pairs=[pair])


if __name__=='__main__':
    import json
    doc = demo()
    with (HERE/'synthetic.json').open('x',encoding='utf8',newline='\n') as f:
        f.write(json.dumps(doc,sort_keys=True,indent=2)+'\n')
    print(digest(doc))
