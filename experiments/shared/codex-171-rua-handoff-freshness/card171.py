"""Check matched exposure, answer records and sensor timing. No new policy requests."""
import argparse
import gzip
import json
from pathlib import Path

from exam171 import HERE, MODELS, encode, need, panel, session, sha, skill, tree
import vla_diag_rua_sensor_age as sensor_age

PILOT = '9727199bb790eb83d7e40e2b40ac466486d83e163bc7ebf2f9878ebc4047531f'
CONTROL = 'bd92de1e1de89c696a37f21c67e259009877f2b8c6d69aa7e3b268a5b14fa3ea'
REST = 'ec16a5dbb36391cab3599cc01ceec6c7dacff0da8550b1d75620eeafb193a92a'


def load():
    a = skill.read(HERE/'pilot.json')
    raw = gzip.decompress((HERE/'rest.json.gz').read_bytes())
    b = json.loads(raw,object_pairs_hook=tree.strict_object)
    need(encode(b)+b'\n' == raw and sha(encode(b)) == REST and session.pilots(a) == PILOT,
         'changed pilot or rest')
    return a,b


def checked(archive=None):
    a,b = load()
    result = session.build(a,b)
    need(encode(result)+b'\n' == skill.raw(HERE/'card.json'), 'published score differs')
    need(sha(encode(sensor_age.control())+b'\n') == CONTROL, 'image-blind control changed')
    if archive is not None:
        images = session.images(archive)
        for k in session.keys('all'):
            panel.packet(k,images)
        for model in MODELS:
            session.verify(model,'pilot',a[model],images)
            session.verify(model,'rest',b[model],images)
    return result


def display(doc):
    for model,row in doc['results'].items():
        print(model,'| new',row['new_calls'],'| reused',row['reused'])
        sensor_age.display(row)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--images',type=Path,nargs=2,metavar=('CURRENT_ZIP','EARLIER'))
    display(checked(ap.parse_args().images))
