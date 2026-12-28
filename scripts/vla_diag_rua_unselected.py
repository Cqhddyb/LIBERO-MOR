"""Six tool orders on arbitrary hand-backs, without outcome labels. Python 3.10+.

Worker schema and first three orders match vla_diag_rua_action_panel. Optional
counterfactuals use the independent evaluator's precommitted, complete pairs.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

if __package__:
    from . import vla_diag_rua_action_panel as panel, vla_diag_rua_order_balance as balance
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import vla_diag_rua_action_panel as panel
    import vla_diag_rua_order_balance as balance

api, menu, forks = balance.api, balance.menu, balance.forks
need, read, NAMES = balance.need, balance.returns.read, balance.NAMES
VERSION = 'rua-unlabelled-six-order-v1'
RULE = 'majority_else_hold'


def register(manifest):
    parent, qs, cells = panel.unlabelled_grid(manifest)
    for cell in cells:
        for view in ('observed', 'gray'):
            for i in range(3):
                q = qs[cell[view, i]]
                old = menu.ending(menu.ORDERS[i])
                need(q['text'].endswith(old), 'unexpected rotation')
                text = q['text'][:-len(old)] + menu.ending(menu.ORDERS[i+3])
                key = api.key(text, q['rgb'])
                extra = dict(text=text, rgb=q['rgb'])
                need(qs.setdefault(key, extra) == extra, 'conflicting visible input')
                cell[view, i+3] = key
        need(len(set(cell.values())) == 12, 'ambiguous observation')
    pin = forks.digest(dict(protocol=VERSION, parent=parent, questions=sorted(qs), rule=RULE))
    return pin, qs, cells


def vote(seq):
    """Invalid is not a vote for HOLD. Report a tie/fallback separately from a HOLD majority."""
    need(len(seq) == 6 and all(w in (*menu.WORDS, 'INVALID') for w in seq), 'invalid ballot')
    if 'INVALID' in seq:
        return 'INVALID', False
    word, count = Counter(seq).most_common(1)[0]
    return (word, False) if count >= 4 else ('HOLD', True)


def contrasts(real, gray, rule):
    def change(x, y):
        pairs = [(a,b) for a,b in zip(x,y,strict=True) if 'INVALID' not in (a,b)]
        return dict(resolved=len(pairs), changed=sum(a != b for a,b in pairs))
    # A missing vote is neither a saved call nor a decision to hold. Count both directions.
    valid = [(a,b) for a,b in zip(real,rule,strict=True) if 'INVALID' not in (a,b)]
    delta = change(real,rule)
    delta.update(saved=sum(a!='HOLD' and b=='HOLD' for a,b in valid),
                 added=sum(a=='HOLD' and b!='HOLD' for a,b in valid),
                 changed_controller=sum(a!=b and 'HOLD' not in (a,b) for a,b in valid))
    need(delta['changed']==delta['saved']+delta['added']+delta['changed_controller'], 'unclassified change')
    return dict(actions=Counter(real), retries=sum(w in ('SWITCH','SAME') for w in real),
                vs_gray=change(real,gray), vs_rule=delta)


def tally(manifest, pins, rows):
    pin, qs, cells = register(manifest)
    words = balance.answers(qs, pins, rows)
    motions = [r['motion'] for r in manifest['returns']]
    def sequence(view):
        return [[words[c[view, i]] for i in range(6)] for c in cells]
    real, gray = sequence('observed'), sequence('gray')
    unique_gray = dict(zip((c['gray',0] for c in cells),gray,strict=True))
    observed = len({c['observed',0] for c in cells})
    need(len(qs) == 6*(observed+len(unique_gray)), 'bad question deduplication')
    choices, fallbacks = zip(*(vote(seq) for seq in real), strict=True)
    menus, decisions = {}, {}
    for i, name in enumerate([*NAMES, RULE]):
        a = [seq[i] for seq in real] if i < 6 else choices
        b = [seq[i] for seq in gray] if i < 6 else [vote(seq)[0] for seq in gray]
        menus[name] = contrasts(a, b, choices)
        decisions[name] = {k:w.lower() for k,w in zip(motions,a,strict=True)}
    return dict(schema=VERSION, pin=pin, returns=len(real), unique_observed=observed,
                questions=len(qs), invalid_questions=sum(w=='INVALID' for w in words.values()),
                recorded_wait_ns=sum(r['wait_ns'] for r in rows),
                observed=balance.response_profile(real), gray=balance.response_profile(list(unique_gray.values())),
                fallbacks=sum(fallbacks), menus=menus, decisions=decisions, physical_score=None)


def project(out, starts, decisions):
    """Use only validated forks.results and register_starts output, never a worker's success flag."""
    need(set(decisions)=={*NAMES,RULE} and out and all(m.keys()==out.keys() for m in decisions.values()),
         'incomplete routing table')
    need(len(out)==2*len(starts) and {p[a] for p in starts for a in forks.POLICIES}==out.keys() and
         all(out[p[a]]['source']==a for p in starts for a in forks.POLICIES), 'unmatched start')
    for k in out:
        seq = [decisions[m][k] for m in NAMES]
        need(all(w in (*forks.RELATIVE,'invalid') for w in seq) and
             decisions[RULE][k]==vote([w.upper() for w in seq])[0].lower(), 'changed consensus')
    rules = {w:dict.fromkeys(out,w) for w in forks.RELATIVE}
    report = {}
    for name, actions in {**rules, **decisions}.items():
        if 'invalid' in actions.values():
            report[name] = None
            continue
        selected = {k:r[forks.resolve(r,actions[k])] for k,r in out.items()}
        ref = forks.score(out,actions)
        item = dict(skill_calls=sum(x['calls'] for x in selected.values()),
                    retries=sum(w!='hold' for w in actions.values()))
        for metric in forks.METRICS:
            def cell(k):
                h, s = out[k]['hold'][metric], selected[k][metric]
                return ('retained' if s else 'lost') if h else ('gained' if s else 'neither')
            pairs = Counter('/'.join(cell(p[c]) for c in forks.POLICIES) for p in starts)
            counts = Counter(cell(k) for k in out)
            check = ref[metric]['policies']['selected']
            need((counts['gained'], counts['lost'], item['skill_calls'], counts['retained']+counts['gained']) ==
                 (check['gains'], check['losses'], check['skill_calls'], check['successes']), 'score mismatch')
            item[metric] = dict(successes=check['successes'], by_start=pairs,
                                **{k:counts[k] for k in ('retained','lost','gained','neither')})
        report[name] = item
    return dict(starts=len(starts), returns=len(out), policies=report, new_episodes=0)


def join(folder, paired_pin, decisions):
    plan, starts = read(folder/'plan.json'), read(folder/'starts.json')
    need(forks.register_starts(plan,starts)==paired_pin, 'changed physical panel')
    out = forks.results(plan, forks.digest(plan), read(folder/'branches.json'))
    return project(out, starts, decisions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    for mode in ('freeze','run','score'):
        p = sub.add_parser(mode)
        p.add_argument('folder', type=Path)
        if mode!='freeze':
            p.add_argument('--pin',required=True)
            p.add_argument('--out',type=Path,required=True)
        if mode=='run':
            p.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
        if mode=='score':
            p.add_argument('--answers',type=Path,required=True)
            p.add_argument('--forks',type=Path)
            p.add_argument('--paired-pin')
    args = parser.parse_args()
    folder = args.folder.resolve(strict=True)
    path = folder/'returns.json'
    need(path.resolve(strict=True)==path and path.is_file(), 'unexpected manifest link')
    manifest = read(path)
    pin, qs, _ = register(manifest)
    pixels = balance.returns.load_pixels(folder,qs)
    if args.mode=='freeze':
        print(pin)
        return
    need(pin==args.pin and not args.out.exists(), 'wrong pin or reused output')
    pins = {k:api.digest(api.payload(q,pixels)[:-1]) for k,q in qs.items()}
    if args.mode=='run':
        need(args.worker, 'missing command')
        rows = menu.original.dispatch(qs,sorted(qs),pixels,args.out/'session',args.worker)
    else:
        need((args.forks is None)==(args.paired_pin is None), 'supply both physical inputs')
        rows = read(args.answers)
    card = tally(manifest,pins,rows)
    if args.mode=='score' and args.forks:
        card['conditional'] = join(args.forks,args.paired_pin,card['decisions'])
    args.out.mkdir(exist_ok=args.mode=='run', parents=True)
    api.transport.save(args.out/'card.json',card)
    print(json.dumps({k:v for k,v in card.items() if k!='decisions'},indent=2,sort_keys=True))


if __name__=='__main__':
    main()
