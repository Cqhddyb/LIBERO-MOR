"""Check a CPU reset receipt; does not replace the actual MuJoCo run."""
import json
from pathlib import Path
import re
import sys

from bank_audit import HERE, need, sha
from native_reset import BRANCHES, PROTOCOL, summarize


def check_fields(rows):
    for row in rows:
        need(set(row)=={'start_id','branches'} and len(row['branches'])==2,'record fields')
        for b in row['branches']:
            if 'exception' in b:
                need(set(b)=={'exception'} and re.fullmatch('[A-Za-z_][A-Za-z_0-9]*',b['exception']), 'exception detail')
                continue
            need(set(b)=={'mm','degrees','moving','off_surface','contact','true_predicates','trace','end'},'branch fields')
            need(all(re.fullmatch('[0-9a-f]{64}',b[k]) for k in ('end','trace')), 'hash')
            need(0<=b['mm'] and 0<=b['degrees']<=180 and
                 bool(b['moving'])==(b['mm']>5 or b['degrees']>5), 'movement')
            for field,n in [('moving',5),('off_surface',5),('true_predicates',4)]:
                need(b[field]==sorted(set(b[field])) and all(type(i) is int and 0<=i<n for i in b[field]),field)
            need(all(0<=a<c<5 for a,c in b['contact']), 'contact index')


def verify(doc):
    need(set(doc)=={'protocol','bank_sha256','stack','parsed','branch_order','summary','rows'},'header')
    need(doc['protocol']==PROTOCOL and doc['bank_sha256']==json.loads((HERE/'candidate.json').read_bytes())['manifest_sha256'], 'input drift')
    need(doc['stack']['mujoco']=='3.4.0' and doc['stack']['robosuite']=='1.4.1', 'simulation')
    need(doc['parsed']==5400 and doc['branch_order']==list(BRANCHES),'parser count or assignments')
    check_fields(doc['rows'])
    need(summarize(doc['rows'])==doc['summary'],'summary drift')
    return doc['summary']


if __name__=='__main__':
    data = (Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'reset.json').read_bytes().replace(b'\r\n',b'\n')
    print(sha(data),verify(json.loads(data)))
