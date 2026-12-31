"""Two choices per turn; the trie sees no prompt, pixels or expected answer."""
from wire379 import SIZE, need, enc
from grammar385 import trie


def values(n):
    need(type(n) is int and n in (2,3), 'wrong number of images')
    return [('first',s) for s in ('near','far')] if n == 2 else [('feedback',b) for b in (True,False)]


def checks():
    return [('For this interface test, output exactly this one JSON object: '+enc({k:v}).decode(),
             [bytes([127])*SIZE]*n,k,v) for n in (2,3) for k,v in values(n)]


def decision(text, field):
    need(field in ('first','feedback') and type(text) is str,'unexpected tool')
    for k,v in values(2 if field == 'first' else 3):
        if text == enc({k:v}).decode():
            return v
    return None


def bind(tokenizer,eos,n,offset):
    labels = [enc({k:v}).decode() for k,v in values(n)]
    paths = [tokenizer.encode(text,add_special_tokens=False) for text in labels]
    need(all(tokenizer.decode(tokens,skip_special_tokens=True,clean_up_tokenization_spaces=False) == text
             for tokens,text in zip(paths,labels,strict=True)), 'token round trip drift')
    mapping = trie(paths,eos)
    def allowed(batch,ids):
        need(batch == 0 and len(ids) >= offset, 'beam or prompt drift')
        return mapping[tuple(ids[offset:].tolist())]
    return allowed
