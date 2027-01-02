"""Read a matched two-dose, two-continuation ledger from an independent organizer."""
import json
from hashlib import sha256
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read494 import compare
from audit494 import verify

VERSION = 'handoff-opportunities-v1'
OPTIONS = ('continue','patch')


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def record(file,expected):
    def pairs(items):
        out = dict(items)
        require(len(out)==len(items),'duplicate JSON key')
        return out
    raw = Path(file).read_bytes()
    require(sha256(raw).hexdigest()==expected,'wrong file digest (hash the exact bytes)')
    return json.loads(raw.decode('utf-8'),object_pairs_hook=pairs)


def token(x):
    return type(x) is str and re.fullmatch('[0-9a-f]{64}',x) is not None


def label(x):
    return type(x) is str and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}',x) is not None


def validated(spec,rows):
    """Require matched initial conditions and suffixes; never impute missing outcomes."""
    require(type(spec) is dict and set(spec)=={'schema','judge','requests','doses','candidate'} and
            spec['schema']==VERSION and token(spec['judge']) and label(spec['candidate']) and
            spec['candidate']!='native','invalid protocol or judge')
    for key in ('requests','doses'):
        ids = spec[key]
        require(type(ids) is list and ids and all(map(label,ids)) and len(ids)==len(set(ids)),
                'empty, invalid or duplicated '+key)
    require(len(spec['doses'])==2,'need two ordered disturbances')
    order = [(q,d) for q in spec['requests'] for d in spec['doses']]
    conditions = ['native',spec['candidate']]
    require(type(rows) is list and len(rows)==len(order)*4,'incomplete physical square')
    grid = {}
    taken = set()
    for row in rows:
        require(type(row) is dict and set(row)=={'request','dose','mode','choice','judge','pre','handoff',
                'suffix','execution','passed'} and type(row['passed']) is bool and row['judge']==spec['judge']
                and all(token(row[k]) for k in ('pre','handoff','suffix','execution')),'missing measurement')
        key = tuple(row[x] for x in ('request','dose','mode','choice'))
        require(all(map(label,key)) and row['execution'] not in taken and key not in grid,'reused receipt or cell')
        grid[key] = row
        taken.add(row['execution'])
    branches = {m:[] for m in conditions}
    for cell in order:
        need = [(*cell,m,b) for m in conditions for b in OPTIONS]
        require(all(k in grid for k in need),'missing requested cell')
        require(len({grid[k]['pre'] for k in need})==1,'mismatched pre-intervention state')
        for b in OPTIONS:
            require(len({grid[(*cell,m,b)]['suffix'] for m in conditions})==1,'changed continuation')
        for m in conditions:
            x,y = [grid[(*cell,m,b)] for b in OPTIONS]
            require(x['handoff']==y['handoff'] and x['suffix']!=y['suffix'],'unpaired branch or identical suffix')
            branches[m].append((x['passed'],y['passed']))
    a,b = branches.values()
    result = compare(a,b)
    verify(a,b,result)
    return result


def external(plan,pin,ledger,seal):
    spec,rows = record(plan,pin),record(ledger,seal)
    return dict(panel='handoff-audit',plan=pin,ledger=seal,spec=spec,result=validated(spec,rows),
                notice='Externally graded branch comparison only; provenance and physics are not certified.')


def text_card(doc):
    s = doc['result']
    return '\n'.join([doc['notice'],
         'Strictly paired sites: {n}; changed opportunity sets: {support_changed}.'.format(**s),
         'Losses using the old best choice: {lost_using_old_choice}; recoverable: {lost_but_recoverable}; '
         'neither continuation works now: {became_impossible}; newly possible: {newly_possible}.'.format(**s)])
