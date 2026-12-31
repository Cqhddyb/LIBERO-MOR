"""Optional host-side observation evidence. No additional sensor reads or changes to scoring."""
from hashlib import sha256
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from paired333 import oc, pin, require, valid

FIELDS = ('instruction','front','wrist','state')
VERSION = 'observed-packet-parts-v1'


def parts(packet):
    """Use the exact immutable bytes passed to both processes, not recaptured images."""
    require(isinstance(packet,oc.Packet) and type(packet.text) is str and packet.text.strip() and
            all(type(b) is bytes for b in packet[1:]) and len(packet.front)==len(packet.wrist)==256*256*3
            and len(packet.state)==36, 'invalid packet layout')
    return {k:sha256(b).hexdigest() for k,b in zip(FIELDS,(packet.text.encode('utf8'),*packet[1:]),strict=True)}


def verify_parts(full, values):
    require(valid(full) and type(values) is dict and set(values)==set(FIELDS) and all(map(valid,values.values()))
            and pin([values[k] for k in FIELDS])==full, 'not the observed packet')


def changed(left, right, before=None, after=None):
    """Return None for unlocalized differences, not an empty set of changes."""
    require(valid(left) and valid(right), 'invalid packet digests')
    for full,record in ((left,before),(right,after)):
        if record is not None:
            verify_parts(full,record)
    if before is None or after is None:
        return [] if left==right else None
    return [k for k in FIELDS if before[k]!=after[k]]


def instrument(predict, records):
    """Wrap a trusted host callback, outside any participant process, inside its clock."""
    require(type(records) is list and not records and callable(predict), 'need a fresh log for each actor')
    def observed(packet):
        tick = oc.CHUNK*len(records)
        require(tick<oc.TICKS, 'extra query')
        records.append(dict(tick=tick,instruction=pin(packet.text),parts=parts(packet)))
        return predict(packet)
    return observed


def bind(reg, wire, upper, skill):
    oc.audit_arm(reg,wire)
    require(type(upper) is list and type(skill) is list and upper is not skill and
            len(upper)==len(skill)==len(wire['rows']) and oc.encode(upper)==oc.encode(skill),
            'missing or inconsistent actor logs')
    for r,c in zip(upper,wire['rows'],strict=True):
        require(type(r) is dict and set(r)=={'tick','instruction','parts'} and type(r['tick']) is int
                and r['tick']==c['tick'] and r['instruction']==reg['instruction'], 'query mismatch')
        verify_parts(c['packet'],r['parts'])
    require(len({r['parts']['instruction'] for r in upper})==1, 'instruction changed during execution')
    return dict(schema=VERSION,wire=pin(wire),observations=[dict(r['parts']) for r in upper])


def validate(reg, wire, record, seal):
    oc.audit_arm(reg,wire)
    if record is None:
        require(seal is None, 'missing sidecar with supplied commitment')
        return [None]*len(wire['rows'])
    require(valid(seal) and pin(record)==seal and type(record) is dict and set(record)=={'schema','wire','observations'}
            and record['schema']==VERSION and record['wire']==pin(wire) and type(record['observations']) is list
            and len(record['observations'])==len(wire['rows']), 'incomplete or unrelated sidecar')
    for c,p in zip(wire['rows'],record['observations'],strict=True):
        verify_parts(c['packet'],p)
    require(len({p['instruction'] for p in record['observations']})==1, 'instruction drift')
    return record['observations']


def prefix(reg, left, right, *, before=None, after=None, before_seal=None, after_seal=None):
    """Localize differences across two permissions for the same registration, never waive them."""
    x = validate(reg,left,before,before_seal)
    y = validate(reg,right,after,after_seal)
    require(left['key']!=right['key'], 'not two arms')
    issues = []
    compared = 0
    for a,b,p,q in zip(left['rows'],right['rows'],x,y,strict=True):
        compared+=1
        channels = changed(a['packet'],b['packet'],p,q)
        if channels!=[]:
            issues.append(dict(tick=a['tick'],channels=channels))
        if a['applied']!=b['applied']:
            break
    return dict(compared=compared,issues=issues,unlocalized=sum(v['channels'] is None for v in issues),score=None)
