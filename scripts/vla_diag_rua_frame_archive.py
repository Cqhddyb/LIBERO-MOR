"""Image-only archive for the recorded two-layout panel. Never give a router the host metadata."""
from collections import Counter
from hashlib import sha256
import json
import re
from zipfile import ZipFile,ZipInfo

SIZE = 256*256*3
PROFILE = 'atlas-frozen-pair-front-then-wrist-rgb256-u8-v1'


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def sha(b):
    return sha256(b).hexdigest()


def pin(obj):
    return sha(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode())


def frame_id(pair):
    require(type(pair) is list and len(pair)==2 and all(type(v) is str and re.fullmatch('[0-9a-f]{64}',v)
            for v in pair),'unknown image digest')
    return sha(bytes.fromhex(''.join(pair)))


def validate(frames):
    require(frames and len(frames)%2==0,'empty or incomplete layout pairs')
    for a,b in zip(frames[::2],frames[1::2],strict=True):
        for side,f in enumerate((a,b)):
            require(set(f)=={'source','layout','slot','scene','seed','reset','image','rgb'} and
                    type(f['layout']) is int and f['layout']==side and f['image']==frame_id(f['rgb']) and
                    all(re.fullmatch('[0-9a-f]{64}',f[k]) for k in ('source','reset')),'incorrect frame binding')
        require(all(a[k]==b[k] for k in ('slot','scene','seed')) and a['rgb'][0]!=b['rgb'][0],
                'need the same scene and seed with two distinct placements')
    require(all(len({d[k] for d in frames})==len(frames) for k in ('source','reset','image')) and
            len({d['slot'] for d in frames})==len({(d['scene'],d['seed']) for d in frames})==len(frames)//2,
            'duplicate reset, source or image')


def pack(frames,reader,dest):
    """reader(record) must return a tuple of front and wrist *bytes*; never serialize its other data."""
    validate(frames)
    with ZipFile(dest,'x') as z:
        for row in frames:
            keys = tuple(row['rgb'])
            name = row['image']
            pair = reader(dict(row,rgb=list(keys)))
            require(type(pair) is tuple and len(pair)==2 and all(type(b) is bytes and len(b)==SIZE for b in pair)
                    and tuple(map(sha,pair))==keys,'frame order, shape or bytes changed')
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100600<<16
            z.writestr(info,b''.join(pair))


def replay(frames,images,first,*,inject=False):
    """Static archive only. A live service additionally needs per-session, tick and permission isolation."""
    validate(frames)
    require(type(first) is int and first in (0,1) and type(inject) is bool and
            set(images)=={d['image'] for d in frames},'bad source or orientation')
    cache,deliveries = {},[]
    stats = Counter(reads=0,references=0,wrong_pair=0,wrong_front=0,wrong_wrist=0)
    for k in range(0,len(frames),2):
        group = frames[k:k+2]
        for i in (first,1-first):
            frame = group[i]
            key = (frame['scene'],frame['seed']) if inject else (PROFILE,frame['reset'])
            for _ in range(8):
                if key not in cache:
                    image = images[frame['image']]
                    require(type(image) is bytes and len(image)==2*SIZE,'missing camera bytes')
                    cache[key] = image
                    stats['reads'] += 1
                raw = cache[key]
                pair = [sha(raw[:SIZE]),sha(raw[SIZE:])]
                donor = group[first] if inject else frame
                require(pair==donor['rgb'],'unexpected image at delivery')
                stats.update(references=1,wrong_pair=int(pair!=frame['rgb']),
                             wrong_front=int(pair[0]!=frame['rgb'][0]),wrong_wrist=int(pair[1]!=frame['rgb'][1]))
                deliveries.append([frame['image'],frame_id(pair)])
    return dict(stats,delivery_digest=pin(deliveries))


def expected(frames,first,*,inject=False):
    """Independent digest ledger, no pixels: infer what a fully specified bad key will return."""
    validate(frames)
    records = []
    for k in range(0,len(frames),2):
        block = frames[k:k+2]
        for f in (block[first],block[1-first]):
            other = block[first] if inject else f
            records.extend([(f,other)]*8)
    return dict(reads=len(frames)//(2 if inject else 1),references=len(records),
                wrong_pair=sum(a['image']!=b['image'] for a,b in records),
                wrong_front=sum(a['rgb'][0]!=b['rgb'][0] for a,b in records),
                wrong_wrist=sum(a['rgb'][1]!=b['rgb'][1] for a,b in records),
                delivery_digest=pin([[a['image'],b['image']] for a,b in records]))
