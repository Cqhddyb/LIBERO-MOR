"""One-shot sensor witness for new RUA hosts. A refusal never triggers a second camera read."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from threading import Lock

VERSION = 'rua-first-view-receipt-v1'
CAMERAS = ('agentview','robot0_eye_in_hand')
CHANNELS = ('handover','front','segmentation','visibility','wrist')


def require(value):
    if not value:
        raise ValueError('invalid, incomplete or unbound first-view receipt')


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',',':'), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode('ascii')).hexdigest()


def valid(value):
    return type(value) is str and len(value)==64 and all(c in '0123456789abcdef' for c in value)


def project(screen):
    """Missing is not different. No pixel array, reset object, path, or raw exception is retained."""
    obj = screen if type(screen) is dict else {}
    rgb = obj.get('rgb')
    fields = {}
    for tag,source,key in (('handover',obj,'start'),('front',rgb,CAMERAS[0]),('segmentation',obj,'mask'),
                           ('visibility',obj,'pixels'),('wrist',rgb,CAMERAS[1])):
        if type(source) is not dict or key not in source:
            fields[tag] = None
            continue
        v = source[key]
        if tag=='visibility':
            ok = type(v) is list and len(v)==3 and all(type(n) is int and n>=0 for n in v) and sum(v)<=256**2
        elif tag=='handover':
            ok = type(v) is dict and valid(v.get('end'))
        else:
            ok = valid(v)
        try:
            fields[tag] = (digest(v) if tag in ('handover','visibility') else v) if ok else 'invalid'
        except (TypeError,ValueError):
            fields[tag] = 'invalid'
    exact = (set(obj)=={'start','rgb','mask','pixels'} and type(rgb) is dict and set(rgb)==set(CAMERAS)
             and all(valid(v) for v in fields.values()))
    return dict(screen=digest(obj) if exact else None,fields=fields)


def explain(trial,reference,observed,stage,payload):
    require(valid(trial) and valid(reference['screen']) and stage in ('freeze_failed','read_failed','returned'))
    for x in (reference,observed):
        require(set(x)=={'screen','fields'} and set(x['fields'])==set(CHANNELS) and
                all(v in (None,'invalid') or valid(v) for v in x['fields'].values()))
        if x['screen'] is not None:
            require(valid(x['screen']) and all(map(valid,x['fields'].values())))
    if stage=='returned':
        require(type(payload) is dict and set(payload)=={'front','wrist'} and
                all(v=='invalid' or valid(v) for v in payload.values()))
    else:
        require(payload is None)
    seen = observed['fields']
    missing = [k for k in CHANNELS if seen[k] is None]
    invalid = [k for k in CHANNELS if seen[k]=='invalid']
    different = [k for k in CHANNELS if valid(seen[k]) and seen[k]!=reference['fields'][k]]
    payload_error = [] if payload is None else [k for k in ('front','wrist')
                                                if not valid(payload[k]) or payload[k]!=seen[k]]
    require(observed['screen']!=reference['screen'] or not different)
    accepted = stage=='returned' and observed['screen']==reference['screen'] and not payload_error
    return dict(version=VERSION,trial=trial,reference=reference,observed=observed,stage=stage,payload=payload,
                different=different,missing=missing,invalid=invalid,payload_error=payload_error,admitted=accepted)


def verify(doc, trial, screen, seal):
    require(digest(doc)==seal and doc['trial']==trial and doc['reference']['screen']==screen)
    rebuilt = explain(trial,doc['reference'],doc['observed'],doc['stage'],doc['payload'])
    require(canonical(rebuilt)==canonical(doc))
    return {k:rebuilt[k] for k in ('admitted','stage','different','missing','invalid','payload_error')}


def image_hash(image):
    if getattr(image,'shape',None)!=(256,256,3) or str(getattr(image,'dtype',None))!='uint8':
        return 'invalid'
    return sha256(image.tobytes()).hexdigest()


class WitnessedViews:
    """Wrap the original strict Views, before any calls. Persist receipt only after the clock stops."""
    def __init__(self, views, trial, screen):
        self._inner = views
        self._trial = trial
        self._reference = project(views.expected)
        require(valid(trial) and valid(screen) and screen==self._reference['screen'])
        self._lock = Lock()
        self._last = -1
        self._pending = None
        self._closed = False
        self._receipt = None

    @property
    def screen(self):
        return self._inner.screen

    @property
    def receipt(self):
        return deepcopy(self._receipt)

    def _mark(self,stage,images=None):
        payload = None
        if stage=='returned':
            pair = images if isinstance(images,(tuple,list)) and len(images)==2 else (None,None)
            payload = dict(front=image_hash(pair[0]),wrist=image_hash(pair[1]))
        self._receipt = explain(self._trial,self._reference,project(self.screen),stage,payload)

    def freeze(self,data,frame):
        with self._lock:
            require(not self._closed and self._pending is None and type(frame) is int and
                    (frame==0 if self._last<0 else frame>self._last))
            try:
                self._inner.freeze(data,frame)
            except BaseException:
                self._closed = True
                if frame==0:
                    self._mark('freeze_failed')
                raise
            self._pending = frame

    def read(self,frame):
        with self._lock:
            require(not self._closed and type(frame) is int and self._pending==frame)
            self._closed = True
            try:
                images = self._inner.read(frame)
            except BaseException:
                if frame==0:
                    self._mark('read_failed')
                raise
            if frame==0:
                self._mark('returned',images)
                require(self._receipt['admitted'])
            self._pending = None
            self._last = frame
            self._closed = False
            return images


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('file',type=Path)
    for name in ('trial','screen','seal'):
        cli.add_argument('--'+name, required=True)
    a = cli.parse_args()
    raw = a.file.read_bytes().replace(b'\r\n',b'\n')
    data = json.loads(raw)
    require(raw==(canonical(data)+'\n').encode('ascii'))
    print(canonical(verify(data,a.trial,a.screen,a.seal)))
