"""Join per-stage action supervision to active, jointly visible training rays."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import read297 as audit
from read297 import p, choices, pin, need, read, HERE
import vla_diag_sampled_visibility as vis


def example(job,target):
    return dict(source=job['scene'],start=job['key'],template='delegate-one-side-to-wooden-tray',
                target=target,layout='L'+str(job['layout']))


def build(arm,train,fit,test):
    audit.instructions('train',fit,train,audit.FIT)
    model = fit[arm]['model']
    identity = dict(model=model['version'],weights=model['weights'],stage=p.VERSION+'-'+arm)
    examples,positions,witnesses = [],[],[]
    for i,(job,view,sample) in enumerate(zip(p.subset('train'),train,model['samples'],strict=True)):
        name = choices.select(job,arm)
        ex = example(job,name)
        need(sample==choices.sample(job,view,arm),'sample mismatch')
        examples.append(dict(example=ex,count=1))
        positions.append([i,0])
        witnesses.append(dict(ordinal=i,example=pin(ex),frame=0,camera='agentview-depth-rays',sensor=view['sensor'],
                              policy_input=sample[1],active=True,area=96**2,pixels=view['hits']))
    training = dict(**identity,scope='sampled_action_targets',expected=16,complete=True,samples=examples)
    requests,pairs = [],[]
    for job,view in zip(p.subset('test'),test,strict=True):
        a,b = p.pair(job)
        need(view['key']==job['key'],'unmatched reset')
        if p.group(a)==p.group(b):
            continue  # These are a separate discrimination check, not a mixed exposure pair.
        control,candidate = (a,b) if p.group(a)==arm else (b,a)
        ids = []
        for obj in (control,candidate):
            ids.append(choices.query_key(obj,view))
            requests.append(dict(**identity,**example(job,obj),geometry_sha256=view['end'],seed=job['seed'],
                                 ticks=280,control_hz=20,id=ids[-1],condition_hidden=True))
        pairs.append(dict(id=job['key'],control=ids[0],candidate=ids[1],control_target=control,candidate_target=candidate))
    contrast = dict(schema=vis.target.VERSION,training=training,requests=requests,pairs=pairs)
    return dict(schema=vis.VERSION,contrast=contrast,positions=positions,views=witnesses)


def check(arm,proof,expected):
    report = vis.audit(proof,expected)
    need(report['visible_pairs']==report['stage_eligible']==len(report['pairs'])==32 and
         report['all_positions']==report['witnessed_positions']==16 and
         all(r['training_starts_with_both']==1 for r in report['pairs'].values()) and
         report['identity']['stage']==p.VERSION+'-'+arm,'invalid exposure')
    return dict(evidence=expected,model=report['identity'],samples=16,pairs=32,index=report['index'],
                outside_stage='unknown',recognition_claim_allowed=False)


def run(views,export=None):
    train,fit = read(HERE/'train-views.json'),read(HERE/'fit.json')
    for field in ('key','end','trace','sensor'):
        need(len({x[field] for x in train+views})==64,'overlapping streams')
    if export is not None:
        export.mkdir(parents=True)
    info = {}
    for arm in p.GROUPS:
        proof = build(arm,train,fit,views)
        info[arm] = check(arm,proof,pin(proof))
        if export is not None:
            p.write(export/(arm+'.json'),proof)
    return info


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    import missing297
    missing297.accepted()
    result = run(read(HERE/'coverage.json')['rows'],args.export)
    need(result==read(HERE/'exposure.json'),'wrong evidence')
    print(p.encode(result).decode())
