"""Recount all object and conditional release decisions. Optional packet-level image check."""
import argparse
import gzip
import json
from pathlib import Path

import exam168 as x
from exam168 import encode, need, panel, session, sha, skill, tree
import vla_diag_rua_held as held

PILOT='85d10d2dd673652031dba302e90170000d9051bb9f58de878851a72f6ad22c57'
REST='a80666ca96175c09fd180aa63f2ff4ce2a34c5e32640bed7b5109db04a6ab4c6'
FIRST='5d018c10d892a599ea6fc87dd08d9c970f244d7acba011b00640056e7bcb1152'


def load():
    a=skill.read(panel.HERE/'pilot.json')
    raw=gzip.decompress((panel.HERE/'rest.json.gz').read_bytes())
    b=json.loads(raw,object_pairs_hook=tree.strict_object)
    need(encode(b)+b'\n'==raw and x.pilots(a)==PILOT and sha(encode(b))==REST,'unverified endpoint records')
    return a,b


def check(archive=None):
    a,b=load()
    result=x.build(a,b)
    need(encode(result)==encode(skill.read(panel.HERE/'card.json')),'score drift')
    images=session.images(archive) if archive else None
    for model in x.MODELS:
        session.verify(model,'pilot',a[model],images)
        session.verify(model,'rest',b[model],images)
        doc=held.cli.transcript(a[model]['rows']+b[model]['rows'],session)
        independent=held.cli.score(doc,session)
        need(all(result['results'][model][k]==v for k,v in independent.items()),'inconsistent external card')
    control=held.cli.score(held.control('A'),session)
    need(sha(encode(control)+b'\n')==FIRST,'wrong constant control')
    return result


def display(doc):
    for model,data in doc['results'].items():
        print('168 |',model,'| distinct queries',data['questions'],'| 0 new robot runs')
        held.display(data)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--images',type=Path,nargs=2,metavar=('LIVING_ZIP','MAIN_PACKETS'))
    display(check(ap.parse_args().images))
