"""External-only union: one call per distinct visible packet, two separate evidence tables."""
from functools import lru_cache
import sys

from exam173 import MenuSession, PIN, cli, encode, need, panel, sha, tree
from panel173 import PARENT, age, f, parse

VERSION = 'rua-sensor-audit-v1'
UNION = 'a967e09dcf401dee07738a5b232a92f6d17e5c8eb239f36c63136d1d1e6e0acf'


@lru_cache(None)
def frozen():
    inputs,texts = {},{}
    for source,pin in ((age,PARENT),(panel,PIN)):
        spec,prompts = source.frozen()
        need(sha(encode(spec))==pin,'wrong source')
        for k,meta in spec['inputs'].items():
            need(meta['mode']=='name' and inputs.setdefault(k,meta)==meta and
                 texts.setdefault(k,prompts[k])==prompts[k],'incompatible duplicate question')
    need(len(inputs)==240,'unexpected union')
    return dict(version=VERSION,age=PARENT,timestamps=PIN,inputs=inputs),texts


def packet(key,data):
    return f.packet(*frozen(),key,data)


def score(answers):
    spec,_ = frozen()
    need(type(answers) is dict and answers.keys()==spec['inputs'].keys(),'missing or unexpected response')
    def report(source):
        return source.score({k:answers[k] for k in source.frozen()[0]['inputs']})
    a,b = report(age),report(panel)
    for split in ('dev','transfer'):
        for arm in ('current','old_opening'):
            row = a[split]['arms'][arm]
            need(all(row[k]==v for k,v in b[split]['arms'][arm].items()),'shared branch drift')
    return dict(version=VERSION,roster=sha(encode(spec)),distinct=len(answers),
                shared=a['distinct']+b['distinct']-len(answers),references=a['references']+b['references'],
                new_physical_episodes=0,age=a,timestamps=b)


class UnionSession(MenuSession):
    def keys(self,part):
        spec,_ = frozen()
        need(part=='all' and sha(encode(spec))==self.pin,'expected the registered whole union')
        return sorted(spec['inputs'])

    def images(self,archive):
        # 171 checks each earlier capture and the 240 views; 173 rechecks sensor/packet binding.
        data = age.images(archive)
        need(encode(panel.build(data)[0])==encode(panel.frozen()[0]),'unbound timestamp inputs')
        return data


def session():
    need(sha(encode(frozen()[0]))==UNION,'combined roster changed')
    return UnionSession(sys.modules[__name__],UNION)
