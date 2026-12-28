"""Use your own paired skill returns. Validate host evidence; never give labels or paths to the worker."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from . import vla_diag_rua_return_check as api
else:
    import vla_diag_rua_return_check as api

VERSION = 'rua-own-returns-v1'
need = api.need
encode = api.transport.encode
unique = api.transport.strict_object
GRAY_PIN = api.digest(api.GRAY)


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def valid_hash(h):
    return type(h) is str and len(h)==64 and all(c in '0123456789abcdef' for c in h)


def classify(r):
    """0/1 = goal predicate, plus 2 for direct support. Strict also requires no finger contact."""
    need(type(r) is dict and set(r)=={'handover','motion','instruction','horizon','window','strict_first',
              'contact_ticks','target_released','rgb'}, 'missing or unexpected evidence')
    need(valid_hash(r['handover']) and valid_hash(r['motion']) and type(r['rgb']) is list and
         len(r['rgb'])==2 and all(map(valid_hash,r['rgb'])) and r['rgb'][0]!=r['rgb'][1], 'bad identity or images')
    need(GRAY_PIN not in r['rgb'], 'reserved gray control in observed images')
    api.prompt(r['instruction'],0)
    need(r['instruction']==r['instruction'].strip(), 'unexpected surrounding whitespace')
    codes,ticks,first = r['window'],r['horizon'],r['strict_first']
    contact,free = r['contact_ticks'],r['target_released']
    need(type(codes) is str and len(codes)==10 and set(codes)<=set('0123') and type(ticks) is int and ticks>=10
         and type(contact) is int and 0<=contact<=10 and type(free) is bool and (contact>0 or free) and
         (first is None or type(first) is int and 10<=first<=ticks), 'inconsistent physical evidence')
    strict = set(codes)<=set('13') and not contact
    need((not strict or first is not None) and (first!=ticks or strict), 'contradictory strict history')
    if first is not None and first>ticks-10:
        # The known strict streak covers the start of the final ten-tick window.
        overlap = first-(ticks-10)
        need(set(codes[:overlap])<=set('13') and contact<=10-overlap, 'inconsistent strict overlap')
    if strict and free and codes=='3'*10:
        return 'positive'
    if first is None and set(codes)<=set('02'):
        return 'negative'
    raise ValueError('not a clear positive or negative; do not relabel an ambiguous return')


def validate(doc):
    need(type(doc) is dict and set(doc)=={'schema','pairs'} and doc['schema']==VERSION and
         type(doc['pairs']) is list and doc['pairs'], 'invalid panel')
    motions,starts,pairs = set(),set(),[]
    for group in doc['pairs']:
        need(type(group) is list and len(group)==2,'expected pairs')
        pair = {}
        for r in group:
            label = classify(r)
            need(label not in pair and r['motion'] not in motions,'duplicate verdict or physical receipt')
            motions.add(r['motion'])
            pair[label] = r['rgb']
        a,b = group
        need(all(a[k]==b[k] for k in ('handover','instruction','horizon')), 'different start, task or budget')
        site = (a['handover'],a['instruction'])
        need(site not in starts, 'duplicate physical request')
        starts.add(site)
        pairs.append(dict(pair,instruction=a['instruction']))
    qs,cells = api.grid(pairs)
    endpoints = [c[label,o] for c in cells for label in ('positive','negative') for o in (0,1)]
    need(len(set(endpoints))==len(endpoints), 'duplicate visible return under the same instruction')
    return pairs,qs


def registration(doc):
    pairs,qs = validate(doc)
    marker = api.digest(encode(dict(protocol=api.VERSION,manifest=doc,questions=sorted(qs))))
    return marker,pairs,qs


def load_pixels(folder,qs):
    """Resolve only the exact visible RGB digests, never arbitrary manifest paths."""
    pixels = {GRAY_PIN:api.GRAY}
    for item in qs.values():
        for h in item['rgb']:
            if h in pixels:
                continue
            need(valid_hash(h),'invalid image digest')
            f = folder/(h+'.rgb')
            need(f.resolve(strict=True)==f and f.is_file() and f.stat().st_size==api.SIZE,'bad RGB source')
            raw = f.read_bytes()
            need(api.digest(raw)==h,'changed camera bytes')
            pixels[h] = raw
    return pixels


def prepare(folder, pin=None):
    folder = folder.resolve(strict=True)
    source = folder/'pairs.json'
    need(source.resolve(strict=True)==source,'unexpected manifest link')
    doc = read(source)
    marker,pairs,qs = registration(doc)
    need(pin is None or valid_hash(pin) and pin==marker,'panel changed after registration')
    pixels = load_pixels(folder,qs)
    packets = {k:api.digest(api.payload(spec,pixels)[:-1]) for k,spec in qs.items()}
    return marker,pairs,qs,pixels,packets


def score(prepared, rows):
    marker,pairs,qs,_,packets = prepared
    answers = {}
    need(type(rows) is list and len(rows)==len(qs), 'missing or extra replies')
    for r in rows:
        need(type(r) is dict and set(r)=={'question','answer','packet','wait_ns'} and
             valid_hash(r['question']) and r['question'] in qs and r['question'] not in answers and
             r['packet']==packets[r['question']] and type(r['wait_ns']) is int and r['wait_ns']>0,
             'duplicate, foreign, or unbound input')
        answers[r['question']] = r['answer']
    return dict(schema=VERSION,pin=marker,host_evidence_only=True,new_robot_trials=0,
                host_wait_ns=sum(r['wait_ns'] for r in rows),**api.grade(pairs,answers))


def demo(folder):
    """An artificial colour channel for integration tests only; not evidence of model ability."""
    folder.mkdir(parents=True)
    pair = []
    for i,colour in enumerate((b'\x10\xc0\x10',b'\xc0\x10\x10')):
        ids = []
        for pixels in (colour*(256**2),bytes([50+i])*api.SIZE):
            ids.append(api.digest(pixels))
            with (folder/(ids[-1]+'.rgb')).open('xb') as f:
                f.write(pixels)
        pair.append(dict(handover=api.digest(b'demo'),motion=api.digest(bytes([i])),instruction='put the cup on the plate',
                         strict_first=None if i else 80,horizon=100,window='0'*10 if i else '3'*10,
                         contact_ticks=0,target_released=True,rgb=ids))
    with (folder/'pairs.json').open('xb') as f:
        f.write(encode(dict(schema=VERSION,pairs=[pair]))+b'\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    modes = ap.add_subparsers(dest='mode',required=True)
    for name in ('demo','freeze','run','score'):
        sub = modes.add_parser(name)
        sub.add_argument('panel',type=Path)
        if name in ('run','score'):
            sub.add_argument('--pin',required=True)
        if name=='score':
            sub.add_argument('--answers',type=Path,required=True)
        if name=='run':
            sub.add_argument('--out',type=Path,required=True)
            sub.add_argument('--worker',nargs=argparse.REMAINDER,required=True)
    a = ap.parse_args()
    if a.mode=='demo':
        demo(a.panel)
    data = prepare(a.panel,getattr(a,'pin',None))
    marker,pairs,qs,pixels,_ = data
    if a.mode in ('demo','freeze'):
        print(marker)
        return
    if a.mode=='run':
        need(a.worker and not a.out.exists(), 'use a trusted worker and a new output directory')
        rows = api.dispatch(qs,sorted(qs),pixels,a.out,a.worker)
    else:
        rows = read(a.answers)
    card = score(data,rows)
    if a.mode=='run':
        with (a.out/'card.json').open('xb') as f:
            f.write(encode(card)+b'\n')
    print(json.dumps(card,indent=2))


if __name__=='__main__':
    main()
