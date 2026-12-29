"""Independent receipt recount for these eight synthetic inputs. Standard library only."""
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = '4d689990d3b1c00302a415a6cf79f5aeee3544405e807148bb0eed20e49f9b46'
RESULT = '09813d8ce8075e27df7707ab08ee743817e85cf17670a0f7db7c79ae7ec510a0'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(items):
    d = dict(items)
    require(len(items)==len(d),'duplicate field')
    return d


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def check(plan, data):
    require(sha256(canonical(plan)).hexdigest()==PLAN,'different panel')
    records = data['rows']
    require(len(records)==8 and set(data)=={'summary','rows'},'unexpected panel length')
    pairs = 0
    text_codes, pixels, bf, packets = {}, {}, {}, set()
    for ix, row in enumerate(records):
        delegated, slot = divmod(ix,4)
        text, frame = divmod(slot,2)
        role = ('direct','delegated')[delegated]
        sentence = 'Move the red toy to the '+('left','right')[text]+'.'
        header = ('{"op": "predict", "state": {"instruction": "'+sentence+'"}, '
                  '"views": ["agentview_image"]}\n').encode()
        # Build both traversals separately, without the array or codec implementation.
        def pixels_in(indices):
            return bytes(v for y in indices for x in indices for v in (x,y,x if frame else 255-x))
        blob = sha256(header+pixels_in(range(256))).hexdigest()
        flipped = sha256(pixels_in(range(255,-1,-1))).hexdigest()
        binding = dict(text=text,image=frame,role=role,packet=blob,rotated=flipped)
        require(binding==plan['rows'][ix] and all(row[k]==v for k,v in binding.items()),'packet binding')
        packets.add(blob)
        require(row['shape']==[1,3,336,336] and row['roundtrip'] is True and
                (row['marker'],row['count'])==(31,47),'token or shape change')
        s = (-1,1)[frame]
        require(row['corners']==[1,1,s,-1,-1,-s],'orientation mismatch')
        for tab,key,name in ((text_codes,text,'ids'),(pixels,frame,'pixels'),(bf,frame,'bf16')):
            require(tab.setdefault(key,row[name])==row[name],'nuisance dependency')
        if delegated:
            require(dict(row,role='direct')==records[slot],'role difference')
            pairs += 1
    require(len(set(text_codes.values()) | set(pixels.values()) | set(bf.values()))==6,'missing contrast')
    require(sha256(canonical(records)).hexdigest()==RESULT,'different receipts')
    summary = dict(schema=plan['schema'],manifest=PLAN,records=RESULT,crossed_inputs=len(records),
                   unique_packets=len(packets),token_streams=len(text_codes),image_tensors=len(pixels),
                   role_pairs=pairs,model_calls=0,physical_trials=0,score=None)
    require(canonical(data['summary'])==canonical(summary),'inconsistent summary')
    return summary


if __name__=='__main__':
    print(check(*(json.loads((HERE/name).read_bytes(),object_pairs_hook=unique)
                  for name in ('input-plan.json','inputs.json'))))
