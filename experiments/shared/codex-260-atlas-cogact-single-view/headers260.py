"""Inspect CogACT structure without loading tensor payloads. Never authorizes a model run."""
import argparse
from hashlib import sha256
import json
from math import prod
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
REVISION = '0f028af0d1e4c9490ebf74d5ad48277618806d613e8f896817c8342a65a4f6b5'
CONFIG = dict(action_dim=7,chunk_size=16,action_model_type='DiT-B',chat_template='dexbotic',
              model_type='dexbotic_cogact',hidden_size=3584,intermediate_size=18944,vocab_size=151920,
              num_hidden_layers=28,num_attention_heads=28,num_key_value_heads=4,mm_hidden_size=1024,
              mm_projector_type='mlp2x_gelu',mm_vision_tower='openai/clip-vit-large-patch14-336',torch_dtype='bfloat16')


def need(ok,why):
    if not ok:
        raise ValueError(why)


def parse(raw):
    def unique(items):
        obj = dict(items)
        need(len(obj)==len(items),'duplicate key')
        return obj
    return json.loads(raw,object_pairs_hook=unique)


def pin(data):
    return sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def shapes(config):
    """Explicit manifest of this archive layout, not inferred by instantiating the class."""
    need(pin({k:config.get(k) for k in CONFIG})==pin(CONFIG),'wrong declared architecture')
    d,v,f,a = (config[k] for k in ('hidden_size','mm_hidden_size','intermediate_size','action_dim'))
    kv = d//config['num_attention_heads']*config['num_key_value_heads']
    inventory = {}

    def unit(name,shape):
        need(name not in inventory,'duplicate shape')
        inventory[name] = shape

    def layer(name,n,m=None,bias=True):
        unit(name+'.weight',[n] if m is None else [n,m])
        if bias:
            unit(name+'.bias',[n])

    layer('model.llm.embed_tokens',config['vocab_size'],d,False)
    layer('lm_head',config['vocab_size'],d,False)
    layer('model.llm.norm',d,bias=False)
    for i in range(config['num_hidden_layers']):
        prefix = f'model.llm.layers.{i}.'
        for part in ('input_layernorm','post_attention_layernorm'):
            layer(prefix+part,d,bias=False)
        for part in ('gate','up'):
            layer(prefix+'mlp.'+part+'_proj',f,d,False)
        layer(prefix+'mlp.down_proj',d,f,False)
        for part in ('q','k','v','o'):
            layer(prefix+'self_attn.'+part+'_proj',kv if part in ('k','v') else d,d,part!='o')
    vision = 'model.mm_vision_tower.vision_tower.vision_model.'
    unit(vision+'embeddings.class_embedding',[v])
    unit(vision+'embeddings.patch_embedding.weight',[v,3,14,14])
    layer(vision+'embeddings.position_embedding',1+(336//14)**2,v,False)
    for part in ('pre_layrnorm','post_layernorm'):
        layer(vision+part,v)
    for i in range(24):
        prefix = vision+f'encoder.layers.{i}.'
        for part in ('layer_norm1','layer_norm2'):
            layer(prefix+part,v)
        for part in ('k','q','v','out'):
            layer(prefix+'self_attn.'+part+'_proj',v,v)
        layer(prefix+'mlp.fc1',4096,v)
        layer(prefix+'mlp.fc2',v,4096)
    layer('model.mm_projector.0',d,v)
    layer('model.mm_projector.2',d,d)
    head = 'model.action_head.net.'
    unit(head+'positional_embedding',[config['chunk_size']+1,768])
    for group,width in [('history',a),('x',a),('z',d)]:
        layer(head+group+'_embedder.linear',768,width)
    unit(head+'z_embedder.uncondition',[1,d])
    layer(head+'t_embedder.mlp.0',768,256)
    layer(head+'t_embedder.mlp.2',768,768)
    for i in range(12):
        prefix = head+f'blocks.{i}.'
        layer(prefix+'attn.qkv',2304,768)
        layer(prefix+'attn.proj',768,768)
        layer(prefix+'mlp.fc1',3072,768)
        layer(prefix+'mlp.fc2',768,3072)
    layer(head+'final_layer.linear',a,768)
    need(len(inventory)==844,'tensor count')
    return inventory


def read_header(stream,size):
    start = stream.read(8)
    need(len(start)==8,'truncated header length')
    n, = struct.unpack('<Q',start)
    need(2<=n<=16<<20 and 8+n<size,'invalid header length')
    body = stream.read(n)
    need(len(body)==n,'truncated header')
    return start+body


def shard(raw,total,expected):
    need(len(raw)>8 and 8+int.from_bytes(raw[:8],'little')==len(raw)<total,'unexpected header size')
    data = parse(raw[8:])
    data.pop('__metadata__',None)
    need(set(data)==set(expected),'missing, extra or misplaced tensor')
    edges = []
    for name,t in data.items():
        need(set(t)=={'shape','dtype','data_offsets'} and t['dtype']=='BF16' and
             all(type(d) is int and d>0 for d in t['shape']) and t['shape']==expected[name],'dtype or shape')
        left,right = t['data_offsets']
        need(type(left) is type(right) is int and right-left==2*prod(t['shape']),'wrong payload size')
        edges.append((left,right))
    end = 0
    for i,j in sorted(edges):
        need(i==end,'gap or overlap')
        end = j
    need(end+len(raw)==total,'trailing or missing data')
    return end


def verify(blobs):
    media = parse((HERE/'media.json').read_bytes())
    pins = media['pins']
    names = set(media['tensors'])
    need(pin(pins)==REVISION and set(blobs)==names|{'config.json','model.safetensors.index.json'},'source identity')
    for k in set(blobs)-names:
        need(pins[k]==[len(blobs[k]),sha256(blobs[k]).hexdigest()],'changed config or index')
    expected = shapes(parse(blobs['config.json']))
    index = parse(blobs['model.safetensors.index.json'])
    mapping = index['weight_map']
    need(set(mapping)==set(expected) and set(mapping.values())==names,'different inventory')
    reports = {}
    for name in sorted(names):
        subset = {k:expected[k] for k,v in mapping.items() if v==name}
        need(len(subset)==media['tensors'][name],'wrong shard count')
        raw = blobs[name]
        size = shard(raw,pins[name][0],subset)
        reports[name] = dict(n=len(subset),header_bytes=len(raw),payload_bytes=size,header_sha256=sha256(raw).hexdigest())
    payload = sum(r['payload_bytes'] for r in reports.values())
    need(type(index['metadata']['total_size']) is int and payload==index['metadata']['total_size'],'wrong total')
    return dict(schema='cogact-header-inspection-v1',registered_media=REVISION,shapes=pin(expected),
                shards=reports,payload_bytes=payload,elements=payload//2,tensors=len(expected),
                payload_read=False,loaded=False,policy_calls=0)


def inspect(folder):
    media = parse((HERE/'media.json').read_bytes())
    blobs = {}
    for name in ['config.json','model.safetensors.index.json',*sorted(media['tensors'])]:
        f = folder/name
        need(f.is_file() and not f.is_symlink() and f.parent==folder and f.is_absolute(),'regular local source required')
        size = f.stat().st_size
        need(size==media['pins'][name][0],'wrong file size')
        with f.open('rb',buffering=0) as stream:
            blobs[name] = read_header(stream,size) if name.endswith('.safetensors') else stream.read()
    return verify(blobs)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('checkpoint',type=Path,help='directory of ordinary checkpoint files, no symlinks')
    data = inspect(cli.parse_args().checkpoint.resolve(strict=True))
    need(pin(data)==pin(parse((HERE/'headers.json').read_bytes())),'different header receipts')
    print(pin(data),data['tensors'],data['payload_bytes'])
