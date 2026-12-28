"""Verify the five public examples off-line with Python 3.10+, without importing the scorer."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
EXAMPLES = {'development_normal':4, 'development_blocked':4, 'transfer_normal':16,
            'transfer_blocked':16, 'learned':272}


def check(condition,message):
    if not condition:
        raise ValueError(message)


def read(path):
    def unique(pairs):
        obj = dict(pairs)
        check(len(obj)==len(pairs),'duplicate key')
        return obj
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def encode(obj):
    return json.dumps(obj,allow_nan=False,sort_keys=True,separators=(',',':')).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def recount(plan,receipts):
    # Use the event fields directly, not the scorer's paired cells, flags or their ordering.
    outcomes = {}
    for r in receipts:
        t = r['terminal']
        check(r['ticket'] not in outcomes,'duplicate receipt')
        first = t['strict_first']
        observed = first is not None and first+20<=plan['ticks']
        check(observed is t['followed'] and observed==(t['strict20'] is not None),'follow-up')
        outcomes[r['ticket']] = (observed,t['strict20'],t['strict'])
    pairs = plan['pairs']
    check(len(outcomes)==2*len(pairs) and set(outcomes)=={p[k] for p in pairs for k in ('left','right')},'coverage')
    common = 0
    counts = Counter()
    for p in pairs:
        (a,u,x),(b,v,y) = outcomes[p['left']],outcomes[p['right']]
        common += a and b
        if u is True and v is True:
            counts[('neither','right_only','left_only','both')[2*int(x)+int(y)]] += 1
    result = None if not counts else dict(n=sum(counts.values()),both=counts['both'],neither=counts['neither'],
                                         left_only=counts['left_only'],right_only=counts['right_only'])
    return common,result


def verify():
    names = {'vla_diag_rua_followup.py','README.md','verify239.py','endpoint_after_pass.json'}
    names.update(f'{case}/{file}.json' for case in EXAMPLES for file in ('plan','expected','receipts'))
    manifest = read(ROOT/'checksums.json')
    check(set(manifest)==names,'incomplete or extra manifest entries')
    for name in sorted(names):
        check(digest((ROOT/name).read_bytes())==manifest[name],name+' changed')
    extra = read(ROOT/'endpoint_after_pass.json')
    check(set(EXAMPLES)==set(extra),'example selection')
    cmd = [sys.executable,'-B','-I','-S',ROOT/'vla_diag_rua_followup.py']
    for case,size in EXAMPLES.items():
        base = ROOT/case
        plan,records,expected = [read(base/(file+'.json')) for file in ('plan','receipts','expected')]
        pin = digest(encode(plan))
        check(len(plan['pairs'])==size and pin==expected['plan']==extra[case]['plan'],'example binding')
        check(subprocess.check_output([*cmd,'freeze',base/'plan.json']).decode().strip()==pin,'pin')
        args = [*cmd,'score',base/'plan.json',base/'receipts.json','--pin',pin]
        common,cells = recount(plan,records)
        check(extra[case]==dict(plan=pin,common_followed=common,terminal_given_both_passed=cells),'recount')
        check(common==expected['common_followed'],'shared opportunity')
        for flags,report in [([],expected),(['--after-pass'],dict(expected,terminal_given_both_passed=cells))]:
            check(encode(json.loads(subprocess.check_output(args+flags)))==encode(report),case+' changed result')
        print(case, size, 'both observable:',common, 'endpoints after both held:',cells)


if __name__=='__main__':
    verify()
