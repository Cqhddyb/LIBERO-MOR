"""Read-only projection of the retired 501 decision archive. No physical grades in the projections."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-501-rua-bystander-transfer'
sys.path[:0] = [str(PREV),str(HERE.parents[2]/'scripts')]
import vla_diag_rua_role_pairs as kit
import observed501 as src
import recount501 as independent
from vla_diag_rua_role_pairs import need, pin, read, save


def scene(screen,names,sign):
    order = (0,1) if sign<0 else (1,0)
    return dict(reset=screen['start']['reset'],mask=screen['mask'],front=screen['rgb']['agentview'],
                pixels=[screen['pixels'][k] for k in order],objects=[names[k] for k in order])


def project(model,report,plan,fit,panels,training,views,training_test):
    examples = []
    for row,img,labels in zip(training['rows'],views['views'],panels['actors'][model]['labels'],strict=True):
        a,b,sign = labels
        entry = scene(img['screen'],row['pair'],img['sign'])
        need(entry['objects'][int(sign>0)].replace('_',' ')==a,'wrong selected slot')
        examples.append(dict(entry,take=a.replace(' ','_'),protect=b.replace(' ','_') if b else None,count=1))
    stage = dict(name='501 slot fit',source=pin([pin(training),pin(views),pin(panels),pin(fit)]),
                 complete=True,expected=len(examples),examples=examples)
    pairs,answers = {},[]
    assigned = []
    for j,r in zip(plan['jobs'],report['rows'],strict=True):
        if model!=j['model']:
            continue
        i = j['index']
        screen = training_test[i]
        q = src.task.generate(i,2*j['slot'])[0]
        entry = scene(screen,q['items'],j['first_sign'])
        need(r['request']==q['request'] and j['front']==entry['front'],'different observation')
        z = pairs.setdefault(i,dict(entry,requests=[None,None]))
        pos = z['objects'].index(q['semantic'][1])
        need(z['requests'][pos] is None,'repeated request')
        z['requests'][pos] = r['request']
        answers.append(dict(request=r['request'],front=j['front'],side=r['side']))
        assigned.append(r)
    p = dict(version=kit.VERSION,actor=fit['models'][model]['sha256'],operation='select target for 6 cm lift',
             training=stage,pairs=list(pairs.values()))
    l = dict(version=kit.VERSION,actor=p['actor'],plan=pin(p),source=pin(report),answers=answers)
    c = kit.score(p,pin(p),l,pin(l))
    role = 'protected_visible' if model[1]=='B' else 'incidental_visible'
    obs = {x['request']:x['correct'] for x in c['rows']}
    need(len(pairs)==8 and len(answers)==16 and obs=={x['request']:x['match'] for x in assigned} and
         set(c['by_role'])=={role} and set(c['by_pair'])=={f'new_pair:{role}+{role}'} and
         all(e['counts']['visible']==16 and e['counts']['target']==0 for e in c['exposure'].values())
         and c['physical_score'] is None,'mismatched projection')
    return p,l,c


def verify(out=None):
    report = src.example()
    independent.audit(report)
    plan,fit,panels,training,views = [read(PREV/(k+'.json')) for k in
                                   ('plan','fit','fit.plan','views.plan','views')]
    training_test = src.bank.v.eligible()[1]
    docs,summary = {},{}
    for k in ('XB','XU','YB','YU'):
        p,l,c = project(k,report,plan,fit,panels,training,views,training_test)
        docs[k] = p,l
        summary[k] = dict(plan=pin(p),seal=pin(l),report=pin(c),requests=c['requests'],starts=c['starts'],
                          by_pair=c['by_pair'])
    for arm in 'BU':
        counts = report['card']['arms'][arm]
        for part,key,source in (('requests','correct_bounds','bounds'),('starts','both_correct_bounds','both_bounds')):
            total = [sum(summary[z+arm][part][key][i] for z in 'XY') for i in (0,1)]
            need(total==counts['match'][source],'different total')
    result = dict(source=pin(report),arms=summary,physical_score=None)
    if out:
        out.mkdir(exist_ok=False)
        for k,(p,l) in docs.items():
            save(out/(k+'.plan.json'),p)
            save(out/(k+'.answers.json'),l)
        save(out/'pins.json',result)
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--export',type=Path)
    cli.add_argument('--record',action='store_true')
    args = cli.parse_args()
    data = verify(args.export)
    if args.record:
        save(HERE/'comparison.json',data)
    need(pin(data)==pin(read(HERE/'comparison.json')),'release changed')
    for k,x in data['arms'].items():
        print(k,'choice bounds',x['requests']['correct_bounds'],'both bounds',x['starts']['both_correct_bounds'])
    print('verified',pin(data))
