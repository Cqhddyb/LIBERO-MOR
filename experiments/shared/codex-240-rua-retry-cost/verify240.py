"""Recount all menus against the same measured branches. No project imports or model dependencies."""
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PINS = {'2b':'84973962ab2ce89c5ef9d1b6614130bb41ee87a6455f9cb00d92e8cccc7e790b',
        '8b':'caf7ef97641f623b8dff5546bfdae649f97f4a3951a638cdd7d39c967aaff98d'}
ORDERS = tuple('-'.join(p) for p in permutations(('hold','same','switch')))
SCRIPTS = ('verify240.py','independent240.py','vla_diag_rua_crossover.py','vla_diag_rua_retry_cost.py')


def require(ok,why):
    if not ok:
        raise ValueError(why)


def unique(items):
    obj = dict(items)
    require(len(obj)==len(items),'duplicate JSON key')
    return obj


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def digest(obj):
    return sha256(json.dumps(obj,separators=(',',':'),sort_keys=True,allow_nan=False).encode()).hexdigest()


def validate(root):
    names = set(SCRIPTS) | {'README.md'} | {f'{worker}/{item}.json' for worker in PINS
             for item in ('plan','choices','branches','expected','card')}
    sums = read(root/'checksums.json')
    require(names==sums.keys(),'incomplete inventory')
    for name in sorted(names):
        require(sha256((root/name).read_bytes()).hexdigest()==sums[name],name+' changed')
    previous = None
    for model,tag in PINS.items():
        directory = root/model
        doc = read(directory/'card.json')
        require(digest(doc)==tag and doc['worker']==model,'wrong model or changed card')
        report = doc['report']
        require(doc['new_episodes']==0 and doc['full_48_score'] is None and
                (doc['starts'],doc['paired_requests'],report['returns'])==(22,23,46),'wrong scope')
        require(digest(read(directory/'expected.json'))==digest(report),'changed reference')
        plan,choices,rows = [read(directory/(key+'.json')) for key in ('plan','choices','branches')]
        common = digest([doc['physical'],plan,rows,report['strict']['fixed'],report['supported']['fixed']])
        require(previous in (None,common),'not the same physical branches')
        previous = common
        require(len(rows)==138 and set(choices)==set(ORDERS) and
                all(len(v)==46 for v in choices.values()),'partial menu or branches')
        require(digest(['rua-retry-cost-v1',digest(plan),choices])==report['pin'],'changed selection')
        require(digest(sorted(rows,key=lambda r:r['key']))==report['branches'],'changed outcomes')


def verify(root=ROOT):
    validate(root)
    def run(file,*args):
        return subprocess.check_output([sys.executable,'-B','-I','-S',root/file,*args])
    lines = ['model menu strict/46 rescued lost retries queries on_rescues preserve_wins match_count']
    for model in PINS:
        directory = root/model
        expected = read(directory/'expected.json')
        cli = 'vla_diag_rua_retry_cost.py'
        pin = run(cli,'freeze',directory).decode().strip()
        require(pin==expected['pin'],'plan or decisions mismatch')
        actual = json.loads(run(cli,'score',directory,'--pin',pin),object_pairs_hook=unique)
        independent = run('independent240.py',directory).decode().strip()
        require(independent==digest(actual)==digest(expected),'recounts do not agree')
        panel = actual['strict']
        for name in ('hold','same','switch',*ORDERS):
            row = panel['menus' if '-' in name else 'fixed'][name]
            if row is None:
                lines.append(f'{model} {name} unavailable')
                continue
            cells = row['vs_hold']
            values = [row['wins'],cells['rescued']['returns'],cells['lost']['returns'],
                      sum(c['retries'] for c in cells.values()),row['calls'],cells['rescued']['calls'],
                      row['oracle_calls_preserve_wins'],row['oracle_calls_match_count']]
            lines.append(' '.join(map(str,[model,name,*values])))
    return '\n'.join(lines)


if __name__=='__main__':
    print(verify())
