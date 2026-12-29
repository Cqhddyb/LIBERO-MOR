"""Recount a refused camera prefix independently; never turn skipped views into failures."""
import json
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
INDEX = '4d9f7b34aef4aaa3ca81898fe29245f6f4458b402f61a39b50e492aa7424c672'
PARTIAL = '916c7003f9a8bc20b54b444fa7514f9c53e8bac660f7f0156d488e049d2e9781'


def require(flag):
    if not flag:
        raise ValueError('not the recorded refusal')


def compare(folder):
    def read(path,pin):
        raw = path.read_bytes()
        require(sha256(raw).hexdigest() == pin)
        return json.loads(raw)
    index = read(folder/'index.json',INDEX)['entries']
    raw = (HERE/'camera-layer-a-partial.json').read_bytes().replace(b'\r\n',b'\n')
    docs = json.loads(raw)
    require(sha256(raw[:-1]).hexdigest() == PARTIAL and raw.endswith(b'\n') and len(index) == 12 and len(docs) == 5)
    outcomes = []
    for entry,doc in zip(index,docs):
        ref = read(folder/entry['path']/'request.json',entry['record'])
        require(doc['request'] == ref['task']['request_id'] == entry['request'])
        exp, actual = ref['expected'],doc['actual']
        require(all(exp[k] == actual[k] for k in ('bddl','seed','end','trace')))
        require(set(actual['rgb']) == set(exp['rgb']) == {'agentview','robot0_eye_in_hand'})
        mismatches = [k for k in exp['rgb'] if exp['rgb'][k] != actual['rgb'][k]]
        outcomes.append(mismatches)
    require(outcomes == [[],[],[],[],['agentview']])
    return dict(matched=4, rejected=1, unmeasured=len(index)-len(docs),
                first_mismatch=docs[-1]['request'], fields=outcomes[-1], score=None)


if __name__ == '__main__':
    print(json.dumps(compare(Path(sys.argv[1])),sort_keys=True))
