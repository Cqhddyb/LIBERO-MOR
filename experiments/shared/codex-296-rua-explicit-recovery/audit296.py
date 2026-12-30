"""Audit published explicit recovery decisions or grade a separately sealed external receipt."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import score296 as score
from score296 import x,h,require
from exam296 import pin,dump,read
import audit295 as old
import recount296 as second
from audit295 import tools


def change(a,b):
    return dict(both=len(a & b), reset_only=len(a - b), fresh_only=len(b - a))


def contrasts(phase,answers):
    """Compare the actual command, not the position of the option in a menu."""
    _, lookup = x.panels()[phase]
    _,_,grid = x.controls()[1][phase]
    records = {}
    for age in x.VIEWS:
        records[age] = []
        for m in range(4):
            r = {}
            for k,panel in grid.items():
                choice = h.decode(answers[lookup[(*k,m,age)]],m)
                r[k] = choice, score.decision(k[1],k[2],panel,choice)
            records[age].append(r)
    menus = []
    for reset,fresh in zip(records['reset'],records['fresh'],strict=True):
        good = {k for k in grid if None not in (fresh[k][0], reset[k][0])}
        row = dict(both_valid=len(good), changed_tool=sum(reset[k][0]!=fresh[k][0] for k in good),
                   changed_retry=sum(reset[k][0][0]!=fresh[k][0][0] for k in good), metrics={})
        for metric in score.PAIR:
            a,b = ({k for k,v in group.items() if v[1][metric]} for group in (reset,fresh))
            row['metrics'][metric] = dict(placements=change(a,b), paired=change(second.both(a),second.both(b)))
        menus.append(row)
    stability = {}
    for age, series in records.items():
        stable = {k for k in grid if len({r[k][0] for r in series})==1 and series[0][k][0] is not None}
        valid = {k for k in grid if all(r[k][0] is not None for r in series)}
        stability[age] = dict(all_valid=len(valid), identical_tool=len(stable),
                              identical_and_right=sum(series[0][k][1]['action_ok'] for k in stable))
    return dict(menus=menus, stability=stability)


def report():
    source = x.e.evaluate()
    require(pin(source)==pin(read(x.e.HERE/'card.json')), 'wrong first dispatches')
    inventory = x.preflight()
    require(pin(inventory)==pin(read(HERE/'panel.json')), 'new exam inventory')
    out = dict(protocol=inventory['protocol'],physical=inventory['physical'],initial=pin(source),new_episodes=0)
    for phase in x.PHASES:
        plan,logs,answers = x.matched(phase)
        items,tapes,_ = x.controls()[1][phase]
        out[phase] = dict(order=pin(plan),images=len(tools.adapter.expected(plan)))
        for peer,log in logs.items():
            folder = x.e.HERE if peer=='8B' else x.e.prior.HERE
            first = read(folder/(phase+'.json.gz'))
            require(pin(first)==source[phase]['receipts' if peer=='8B' else 'prior'],'changed first decisions')
            original = old.dispatch(items,'forward',first)
            table = score.score(phase,answers[peer],original)
            rows = second.independent(items,tapes,plan,log,first,old.api,table)
            delta = contrasts(phase,answers[peer])
            for age,blocks in rows.items():
                stable = {k for k in blocks[0] if len({b[k][0] for b in blocks})==1 and blocks[0][k][0] is not None}
                require(delta['stability'][age]['identical_tool']==len(stable) and
                        delta['stability'][age]['identical_and_right']==len(second.sets(blocks,'action_ok')),
                        'command stability disagreement')
            for m,change_set in enumerate(delta['menus']):
                for metric, values in change_set['metrics'].items():
                    a,b = [second.sets([rows[age][m]],metric) for age in ('reset','fresh')]
                    require(values==dict(placements=change(a,b), paired=change(second.both(a),second.both(b))),
                            'counterfactual disagreement')
            out[phase][peer] = dict(log=pin(log),initial=pin(first),timing=x.e.prior.meters(log),
                                    card=table, contrasts=delta)
    return out


def external(phase,participant,doc,seal):
    """No scores for missing replies; no invented historical first dispatch by a new model."""
    require(h.valid(seal) and pin(doc)==seal, 'answer seal mismatch')
    spec = x.plan(phase)
    require(pin(spec)==read(HERE/'panel.json')[phase]['order'], 'wrong order')
    replies = tools.adapter.check_receipt(spec,participant,doc)
    return dict(phase=phase,profile=participant,order=pin(spec),physical=x.controls()[0],answers=seal,
                decision=score.score(phase,replies), contrasts=contrasts(phase,replies),
                host_wait_ns=sum(q['wait_ns'] for q in doc['events']), checkpoint_authenticated=False,
                independent_live_rollout=False,initial_selection_available=False)


def display(doc):
    print('transfer: peer view rotation | invalid retry retry_ready first_ok second_ok action_ok witnessed + - capture | paired_action paired_witness paired_both | selected_witness selected_capture')
    for peer in x.PEERS:
        a = doc['transfer'][peer]
        print(peer, a['log'],a['timing'],a['contrasts']['stability'])
        for age, view in a['card']['views'].items():
            for entry in view['menus']:
                q, selected = entry['forced'],entry['selected_forward']['counts']
                print(peer,age,entry['rotation'],*[q[k] for k in ('invalid','retry','retry_on_ready','first_ok',
                      'second_ok','action_ok','witnessed','gain_witnessed','loss_witnessed','captured_witnessed')],
                      '|',*[entry['pairs'][k]['paired'] for k in ('action_ok','witnessed','correct_witnessed')],
                      '|',selected and selected['witnessed'],selected and selected['captured_witnessed'])
            print('intersection',view['all_rotations']['correct_witnessed'])
    print('digest',pin(doc))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='mode',required=True)
    q = sub.add_parser('verify')
    q.add_argument('--write',action='store_true')
    for mode in ('images','run','grade'):
        q = sub.add_parser(mode)
        q.add_argument('phase',choices=x.PHASES)
        if mode!='images':
            q.add_argument('profile')
        if mode=='grade':
            q.add_argument('file',type=Path)
            q.add_argument('seal')
        if mode=='run':
            q.add_argument('archive',type=Path)
            q.add_argument('out',type=Path)
            q.add_argument('argv',nargs=argparse.REMAINDER)
    args = p.parse_args()
    if args.mode=='verify':
        result = report()
        if args.write:
            tools.adapter.save(HERE/'card.json',result)
        require(pin(result)==pin(read(HERE/'card.json')),'different published counts')
        display(result)
    elif args.mode=='grade':
        print(dump(external(args.phase,args.profile,tools.parse(args.file),args.seal)).decode())
    else:
        plan = x.plan(args.phase)
        require(pin(plan)==read(HERE/'panel.json')[args.phase]['order'],'unregistered inputs')
        if args.mode=='images':
            print(dump(tools.adapter.expected(plan)).decode())
        else:
            print(tools.run(plan,args.profile,args.archive,args.out,args.argv))
