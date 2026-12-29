"""Bind both workers to exactly the same tokens. No test-trajectory join here."""
import argparse
import gzip
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PAST = HERE.parent/'codex-251-rua-anonymous-skill-choice'
sys.path[:0] = [str(HERE),str(PAST)]
import host253 as small
import seal251 as large
from seal251 import SCHEDULE, digest, encode, need, read, save
import vla_diag_rua_binding as paired

MODEL = '4e8e41d156879f25b23a9eea3a43244361d583d50d35d0b4d446fcf359d9439d'
GATE = '94434488db3db950648da7f610469a6a31876a981fd3927a8865fde57062cb40'
PILOT = 'dd82262fbbf4e593d1151aa2fbda5c31880bd77dc9ced18c1c80d2070f36d3fe'
REST_8 = '7881f78c197db32780079a487045c15c7f75636d7ab38978ec06b41fdebdf345'
LOCK_8 = '8088ef6ddde55d33da190382e2738968c077b8cdafd58c59b5cb1f29f15db9e5'


def sequence(doc):
    return [(r['question'],r['input_tokens'],r['token_digest'])
            for r in doc['gate']['checks']+[x['worker'] for x in doc['calls']]]


def verified(rest):
    manifest,_ = large.e.frozen()
    need(digest(manifest)==SCHEDULE and digest(small.worker.profile())==MODEL,'wrong registration')
    evidence8,chosen8 = large.verified(REST_8)
    need(digest(chosen8)==LOCK_8 and encode(chosen8)==encode(read(PAST/'selection.json')) and
         encode(evidence8)==encode(read(PAST/'answers.json.gz')),'unverified historical file')
    seen,calls = set(),[]
    for name,ids,stamp in [('gate.json',[],'bfad7723fc6f72a6beabee29b235f1053a74adc7d5a9ff5ddbe6b4384f8f2c85'),
                           ('pilot.json',manifest['pilot'],PILOT), ('rest.json.gz',manifest['rest'],rest)]:
        doc = read(HERE/name)
        other = read(PAST/name)
        need(small.verify(doc,ids,GATE)==stamp and sequence(doc)==sequence(other)
             and doc['gate']['ids']==other['gate']['ids'],'token, order or worker mismatch')
        for row in doc['calls']:
            w = row['worker']
            seen.add(w['token_digest'])
            calls.append(dict(question=w['question'],logits=w['logits'],wait_ns=row['wait_ns'],local_ns=w['local_ns']))
    need(len(seen)==len(calls)==1366,'token alias')
    evidence2 = dict(schema=paired.single.SCHEMA,schedule=SCHEDULE,worker=MODEL,calls=calls)
    chosen2 = paired.single.freeze(manifest,SCHEDULE,MODEL,evidence2)
    both2 = paired.freeze(manifest,SCHEDULE,MODEL,evidence2)
    both8 = paired.freeze(manifest,SCHEDULE,large.MODEL,evidence8)
    return {'answers.json.gz':evidence2,'selection.json':chosen2,'dual2.json.gz':both2,'dual8.json.gz':both8}


def publish(rest,write=False):
    files = verified(rest)
    if write:
        need(not any((HERE/n).exists() for n in files),'already frozen')
        for name,obj in files.items():
            if name.endswith('.gz'):
                with (HERE/name).open('xb') as f:
                    f.write(gzip.compress(encode(obj)+b'\n',mtime=0))
            else:
                save(HERE/name,obj)
    need(all(encode(obj)==encode(read(HERE/name)) for name,obj in files.items()),'file changed')
    return dict(pins={name:digest(obj) for name,obj in files.items()},cost=files['dual2.json.gz']['total'],score=None)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rest',required=True)
    ap.add_argument('--write',action='store_true')
    a = ap.parse_args()
    print(publish(a.rest,a.write))
