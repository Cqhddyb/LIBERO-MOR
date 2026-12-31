"""Reconstruct the historical claim-gate examples without a participant or simulator."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path[:0] = [str(HERE.parents[2]/'scripts'), str(SHARED/'codex-137-rua-tree-real-worker'),
                str(SHARED/'codex-341-rua-physical-pipes')]
import vla_diag_rua_claim_gate as gate
from vla_diag_rua_claim_gate import encode, load, pin, require
import vla_diag_rua_endpoint_check as judge

LEDGER = '9a00658ce5508b96c2f6984a81679c43f45f5b25e1a36749b953724e9537e79a'
PATHS = ('08f06f714ffa7a9203c54535c5773e82dfaad6f1af09940ece56ccfff5a302b2',
         '829c7ec502afe336ab75830ab3268c0a751276063edb099a884f7a7c335c7d4a')
PIPES = 'bd39c8d3c6d8bd66b5b0d28e3e9375cee70f3a44d0542c3018a889918f02f408'


def verdict(path, goal):
    """Friendly names -> the independent judge's measurement-only input."""
    names = ('chocolate_pudding', 'cream_cheese', 'plate', 'basket', 'white_yellow_mug')
    roles = {k+'_1':v for k,v in zip(names, 'abprx', strict=True)}
    data = path['process']
    terminal, side = data['terminal'], data['collateral']
    fingers = dict.fromkeys('abprx', 0)
    for body,n in terminal['terminal_contact_steps'].items():
        fingers[roles[body]] = n
    others = {roles[k]:{f:v[f] for f in ('contact_ticks','max_deg','max_mm')} for k,v in side['by_body'].items()}
    windows = dict(zip(judge.ATOMS, path['endpoint']['window'], strict=True))
    outcome = judge.physical(goal, 280, terminal['horizon'], dict(windows=windows, finger_ticks=fingers,
                             other_union=side['contact_ticks'], others=others))
    require(outcome['strict'] is terminal['strict'] and outcome['tolerant'] is data['quality']['tolerant']
            and outcome['supported'] is path['endpoint']['supported'][goal], 'physical disagreement')
    return {k:outcome[k] for k in gate.OUTCOMES}


def measurement(registered, request, arm, replay, labels, declaration=None):
    physical = dict(ticket=gate.ticket(registered, request, arm), goal=request['goal'], replay=replay,
                    ticks=280, **labels)
    report = None if declaration is None else dict(path=pin(physical), **declaration)
    return dict(physical=physical, report=report)


def trees():
    import card137 as source
    bank = source.e.bank()
    original = source.checked()
    require(original['ledger'] == LEDGER and original['roster'] == bank.pin and
            tuple(original[k]['paths'] for k in ('selected','archived')) == PATHS, 'changed source')
    submitted = load(source.HERE/'answers.json')
    small = {r['question']:r['answer'] for r in submitted['answers']}
    left, used = bank.play(lambda k,t,r:small[k])
    require(used == small and bank.report(left, used) == original['selected'], 'changed 2B answers')
    require(bank.original() == original['archived'], 'original online records differ')
    live = source.tree.parents()[1]
    arms = [dict(name='2B', config=pin([bank.pin, source.e.model.profile()])),
            dict(name='8B', config=pin([bank.pin, live[0]['trace']['manifest_sha256']]))]
    require(len(left)==len(live)==40, 'tree roster')
    for split,sl in [('dev',slice(8)), ('transfer',slice(8,40))]:
        requests, values = [], []
        for a,b in zip(left[sl], live[sl], strict=True):
            case, row = a['case'], b['row']
            require(case.key==row['key'] and case.goal==row['goal'] and case.fault is row['fault']
                    and (case.init==0)==(split=='dev'), 'wrong question or split')
            request = dict(id=case.key, start=pin([bank.pin,case.init]), goal=pin(case.goal),
                           condition='blocked' if case.fault else 'normal')
            requests.append(request)
            leaf = bank.ends[source.tree.node(case,a['history'][:3])]
            require(encode(source.tree.evidence.physical(leaf,case.goal))==encode(a['physical'])
                    and pin(row['physical'])==row['replay'], 'different measured branch')
            q = b['queries'][3]
            question = source.sha(bytes.fromhex(q['prompt']+''.join(row['online']['decisions'][3]['rgb'])))
            for h,p,question_id,choice in [(leaf['replay'],a['physical'],a['refs'][3],a['history'][3]),
                                           (row['replay'],row['physical'],question,q['reply']['choice'])]:
                require(choice in ('DONE','FAILED'), 'unexpected unavailable answer in archive')
                values.append((h,verdict(p,case.goal),dict(status='agent',question=question_id,answer=choice)))
        plan = dict(schema=gate.VERSION,horizon=280,reports=True,arms=arms,requests=requests)
        frozen = gate.freeze(plan)
        rows = [measurement(frozen,requests[i//2],arms[i%2],*value) for i,value in enumerate(values)]
        yield split,plan,rows


def pipes():
    import read341 as src
    doc = src.old.load(src.HERE/'physical.json.gz')
    result = src.verify(doc,PIPES)
    require(encode(result)==encode(load(src.HERE/'card.json')), 'physical card changed')
    jobs = src.tickets()
    reg = jobs[0]['registration']
    arms = [dict(name=k,config=pin([reg['upper'],reg['skill'],k])) for k in src.oc.ARMS]
    requests, values = [], []
    for i in (0,4):
        job, trials = jobs[i],doc['trials'][i:i+4]
        assignment = job['registration']
        require(all(reg[k]==assignment[k] for k in ('upper','skill','instruction')), 'mixed controller fit')
        requests.append(dict(id=pin(assignment),start=assignment['start'],goal=assignment['instruction'],
                             condition='on-fit'))
        by_arm = {r['wire']['arm']:r for r in trials}
        for arm in arms:  # The original execution order rotates, the comparison order does not.
            r = by_arm[arm['name']]
            require(r['wire']['key']==src.oc.trial_key(assignment,arm['name']), 'wrong permission')
            values.append((r['replay'],{k:result['trials'][r['id']][k] for k in gate.OUTCOMES}))
    plan = dict(schema=gate.VERSION,horizon=280,reports=False,arms=arms,requests=requests)
    frozen = gate.freeze(plan)
    return 'pipes',plan,[measurement(frozen,requests[i//4],arms[i%4],*v) for i,v in enumerate(values)]


def build():
    for name,plan,rows in (*trees(),pipes()):
        yield name,plan,rows,gate.score(plan,gate.freeze(plan),rows,pin(rows))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--export', type=Path, help='write a new directory; otherwise check all published files')
    args = cli.parse_args()
    dest = args.export or HERE/'examples'
    if args.export:
        dest.mkdir(exist_ok=False)
    for name,plan,rows,card in build():
        for label,content in [('plan',plan), ('records',rows), ('card',card)]:
            path = dest/(name+'-'+label+'.json')
            if args.export:
                with path.open('xb') as file:
                    file.write(encode(content)+b'\n')
            else:
                require(encode(load(path))==encode(content), 'published file changed: '+path.name)
        print(name, pin(plan), pin(rows), pin(card))


if __name__ == '__main__':
    main()
