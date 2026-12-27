"""Recount the paired timestamp receipts and check the sensor-only transport control."""
import argparse
import gzip
import json
from pathlib import Path

from exam173 import HERE, MODELS, encode, need, panel, session, sha, skill, tree
import vla_diag_rua_sensor_audit as sensor

PILOT = '15d67a9d5bfed138a42a577322186cd2d0ed8fb2fcf7900706172a83b5ca4b39'
REST = '2ced8cd17dda27880e247ee83da74f2317fc2a51c7e88d46263e8ce0dee8f085'
CONTROL = '7c437e2b91fb540c24e2f3b328c173a37442cb302b1e052637e4c77d2a15ef3e'


def load():
    pilot = skill.read(HERE/'pilot.json')
    raw = gzip.decompress((HERE/'rest.json.gz').read_bytes())
    rest = json.loads(raw,object_pairs_hook=tree.strict_object)
    need(raw==encode(rest)+b'\n' and session.pilots(pilot)==PILOT and sha(encode(rest))==REST,
         'pilot or final partition changed')
    return pilot,rest


def checked(archive=None):
    a,b = load()
    result = session.build(a,b)
    need(encode(result)+b'\n'==skill.raw(HERE/'card.json'),'timestamp card changed')
    need(sha(encode(sensor.control())+b'\n')==CONTROL,'opening-only reference changed')
    if archive is not None:
        data = session.images(archive)
        for k in session.keys('all'):
            panel.packet(k,data)
        for model in MODELS:
            session.verify(model,'pilot',a[model],data)
            session.verify(model,'rest',b[model],data)
    return result


def display(doc):
    for model,row in doc['results'].items():
        print('173 |',model,'| new',row['new_calls'],'| reused',row['reused'])
        sensor.timestamps(row)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--images',type=Path,help='optional verified current RGB archive')
    display(checked(ap.parse_args().images))
