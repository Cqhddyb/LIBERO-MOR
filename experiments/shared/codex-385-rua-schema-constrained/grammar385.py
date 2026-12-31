"""Finite tool language. Never inspect prompt text, pixels or expected answers here."""
from wire379 import CAP, enc, need, SIZE


def values(n):
    need(type(n) is int and n in (2,3),'unsupported request')
    return [('tool',v) for v in ('keep','redirect')] if n==2 else [('aligned',v) for v in (True,False)]


def checks():
    return [('For this interface test, output exactly this one JSON object: '+enc({k:v}).decode(),
             [bytes([127])*SIZE]*n,k,v) for n in (2,3) for k,v in values(n)]


def trie(paths,eos):
    need(len(paths)==2 and type(eos) is int and all(0<len(x)<CAP and
         all(type(t) is int and t>=0 and t!=eos for t in x) for x in paths),'bad token paths')
    a,b = paths
    need(a[:len(b)]!=b and b[:len(a)]!=a,'ambiguous output')
    out = {}
    for seq in paths:
        for k,t in enumerate([*seq,eos]):
            out.setdefault(tuple(seq[:k]),set()).add(t)
    need(sum(len(v)>1 for v in out.values())==1,'missing semantic choice')
    return {k:sorted(v) for k,v in out.items()}


def bind(tokenizer,eos,n,offset):
    labels = [enc({k:v}).decode() for k,v in values(n)]
    paths = [tokenizer.encode(text,add_special_tokens=False) for text in labels]
    need(all(tokenizer.decode(seq,skip_special_tokens=True,clean_up_tokenization_spaces=False)==text
             for seq,text in zip(paths,labels,strict=True)), 'token round trip changed JSON')
    mapping = trie(paths,eos)
    def allowed(batch,ids):
        need(batch==0 and len(ids)>=offset,'beam or prompt length changed')
        return mapping[tuple(ids[offset:].tolist())]
    return allowed
