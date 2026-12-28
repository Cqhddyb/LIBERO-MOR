"""Check synthetic-only 8B recovery against the archived 200 gate, before dispatching real questions."""
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = 'e6f1130f2be0470b470d86eca4f23ae7f464cd2f74bfca67de3311c8d4421a5d'
LOCK = 'f109100a3c809830a729b2af81268c091fd48d1e8ca1c7677cdb3bc728d53b78'
PLAN = '07ffa68164a77347d31c69492935798197e7dacf1ec2fe891d36af29407bf16d'
SOURCE = '5b5abf34ef7cfc5bfe5cbf63ec9ca7c41287d8cdf1f9a4c4913ba36babdf8e08'


def need(ok,why):
    if not ok:
        raise ValueError(why)


def read(path):
    def unique(pairs):
        answer = dict(pairs)
        need(len(answer)==len(pairs),'duplicate key')
        return answer
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def pin(doc):
    return sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def profile():
    source = read(HERE.parent/'codex-200-rua-three-way-delegation'/'first_answers.json')
    lock = read(HERE/'8b-runtime-lock.json')
    plan = read(HERE/'plan.json')
    need(pin(lock)==LOCK and pin(plan)==PLAN and pin(source)==SOURCE,'wrong release, worker or dependency lock')
    worker = plan['workers']['8b']
    for k,v in source['gate']['profile'].items():
        need((all(worker['sources'].get(name)==digest for name,digest in v.items()) if k=='sources'
              else pin(worker[k])==pin(v)), 'incompatible original worker')
    need(all(pin({k:v for k,v in c.items() if k!='local_ns'})==GATE for c in source['gate']['checks']),
         'different archived synthetic probe')
    return worker


def gate(value):
    need(type(value) is dict and set(value)=={'profile','checks'} and pin(value['profile'])==pin(profile()) and
         type(value['checks']) is list and len(value['checks'])==2,'missing controls or wrong process')
    for c in value['checks']:
        need(type(c) is dict and type(c.get('local_ns')) is int and c['local_ns']>0 and
             pin({k:v for k,v in c.items() if k!='local_ns'})==GATE,'8B synthetic check differs from 200')
    return GATE


def certify(doc):
    need(type(doc) is dict and set(doc)=={'schema','protocol','wheels','checkpoint','gate','questions'} and
         doc['schema']=='rua-synthetic-only-8b-v1' and doc['protocol']==PLAN and doc['wheels']==LOCK and
         doc['checkpoint']==profile()['model'] and doc['questions']==[], 'not the registered synthetic-only run')
    return gate(doc['gate'])


def check():
    return certify(read(HERE/'8b-gate.json'))


if __name__=='__main__':
    print(check())
