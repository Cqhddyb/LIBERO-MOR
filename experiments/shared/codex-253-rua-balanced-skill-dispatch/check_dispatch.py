"""Standalone evaluator for the released anonymous two-skill exam. No model calls."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE if (HERE/'scripts').is_dir() else HERE.parents[2]
SHARED = ROOT/'experiments/shared'
SOURCE = SHARED/'codex-250-rua-target-transfer'
EXAM = SHARED/'codex-251-rua-anonymous-skill-choice'
TEST = SHARED/'codex-253-rua-balanced-skill-dispatch'
PLAN = '7ffe8f43d116769fa320e70808da8740a6caa631ac6d5400e048607192b5891f'
RECEIPT = '2560ab927c70994bc97cf3b519bae98f5235c50807732867725fa93184b3a1d2'
SCHEDULE = '88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf'
RESULT = '1efd58a1950f9cdb52080dbc9b124d235112d4f690a1f1fe72f966b2e071b608'


def check(ok,message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    check(len(obj)==len(pairs),'duplicate JSON key')
    return obj


def read(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix=='.gz' else data,object_pairs_hook=unique)


def verify_files():
    if ROOT!=HERE:
        return
    for key,stamp in read(ROOT/'checksums.json').items():
        name = PurePosixPath(key)
        p = ROOT/name
        check(not name.is_absolute() and '..' not in name.parts and '\\' not in key and ':' not in key and
              p.resolve(strict=True)==p and p.is_file() and p.is_relative_to(ROOT) and
              sha256(p.read_bytes()).hexdigest()==stamp,'missing or different kit member')


verify_files()
sys.path[:0] = [str(ROOT/'scripts'),str(TEST)]
import vla_diag_rua_binding as binding
import vla_diag_rua_binding_card as cards
from vla_diag_rua_skill_choice import schedule, packet, digest, encode, ROLES


def opportunities(baseline):
    n = baseline['n']
    left,right = [baseline['policies'][s]['strict']['yes'] for s in ('left','right')]
    both = baseline['both']
    ceiling = n-baseline['neither']
    check(ceiling==left+right-both,'inconsistent alternatives')
    return dict(requests=n,both=both,neither=n-ceiling,only_left=left-both,only_right=right-both,
                fixed_left=left,fixed_right=right,oracle=ceiling,max_gain_over_better_fixed=ceiling-max(left,right))


def reference():
    import independent253
    rebuilt = independent253.rebuild()
    check(digest(rebuilt)==RESULT and encode(rebuilt)==encode(read(TEST/'card.json')),'independent audit failed')
    out = {}
    for name,tag in [('2B','old'),('8B','new')]:
        group = rebuilt['workers'][tag]
        card = group['card']
        out[name] = {role:dict(strict_out_of_248={v:group['answers'][role][v]['strict']['yes']
                                            for v in binding.single.BINDINGS},
                               binding_consistency=card['paired'][role]['all'],
                               two_presentations=group['answers'][role]['dual'],
                               costs=group['costs'][role]) for role in ROLES}
    return dict(verified=RESULT,opportunities=opportunities(card['baseline']),reference=out,external_score=None)


def decide(manifest,worker,answers):
    one = binding.single.freeze(manifest,SCHEDULE,worker,answers)
    two = binding.freeze(manifest,SCHEDULE,worker,answers)
    return dict(single=one,dual=two)


def external(plan,manifest,worker,evidence,frozen,lock):
    check(digest(frozen)==lock and encode(decide(manifest,worker,evidence))==encode(frozen),
          'answers or commitment differ from the recorded choices')
    # Only the grade command examines the outcome ledger for a new submission.
    ledger = read(SOURCE/'outcomes.json.gz')
    one,two = frozen['single'],frozen['dual']
    result,votes = cards.submission(plan,PLAN,manifest,SCHEDULE,worker,evidence,one,digest(one),two,digest(two),
                                   ledger,RECEIPT)
    data = ledger['outcomes']
    pairs = [[data[k]['strict'] for k in keys] for route in plan['routes'] for group in route['groups']
             for keys in group['starts'][1]['keys']]
    result['answers'] = {}
    for name in ROLES:
        identical = [q[name][0]==q[name][1] for q in manifest['positions']]
        result['answers'][name] = {view:cards.summary(pairs,v,identical) for view,v in votes[name].items()}
    return dict(decision_digest=lock,opportunities=opportunities(result['card']['baseline']),external_score=result)


def main(args):
    if args.action=='verify':
        return reference()
    plan = read(SOURCE/'plan.json')
    manifest,texts = schedule(plan,PLAN,read(EXAM/'source.json'))
    check(digest(manifest)==SCHEDULE and manifest==read(EXAM/'schedule.json'),'wrong exam roster')
    if args.action=='questions':
        order = manifest['pilot']+manifest['rest']
        with args.out.open('xb') as f:
            for q in order:
                f.write(packet(texts[q])+b'\n')
        return dict(schedule=SCHEDULE,unique=len(order),logical=6*len(manifest['positions']))
    evidence = read(args.answers)
    if args.action=='freeze':
        record = decide(manifest,args.worker,evidence)
        with args.out.open('xb') as f:
            f.write(encode(record)+b'\n')
        return dict(decision_digest=digest(record),cost=record['dual']['total'],external_score=None)
    return external(plan,manifest,args.worker,evidence,read(args.decisions),args.locked)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='action',required=True)
    commands.add_parser('verify')
    for action in ('questions','freeze','grade'):
        sub = commands.add_parser(action)
        if action!='questions':
            sub.add_argument('--worker',required=True)
            sub.add_argument('--answers',type=Path,required=True)
        if action=='grade':
            sub.add_argument('--decisions',type=Path,required=True)
            sub.add_argument('--locked',required=True)
        else:
            sub.add_argument('--out',type=Path,required=True)
    print(json.dumps(main(cli.parse_args()),sort_keys=True,allow_nan=False,indent=2))
