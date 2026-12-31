"""Byte boundary for a two-turn image-to-tool worker. No simulator or evaluator imports."""
import json
from hashlib import sha256

SIZE = 256*256*3
CAP = 24
TOOLS = ('keep','redirect')
RULES = {
    'keep': 'continue the original path to the original position of the requested object',
    'redirect': 'shift the path 9 cm sideways toward the outer edge of the table, then finish the slide',
}


def need(ok, what):
    if not ok:
        raise ValueError(what)


def enc(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')


def sha(data):
    return sha256(data).hexdigest()


def route(instruction, flip):
    need(type(flip) is bool, 'unknown menu')
    tools = TOOLS[::-1] if flip else TOOLS
    menu = '\n'.join(enc({'tool':name}).decode()+' = '+RULES[name] for name in tools)
    return (f'User: {instruction}.\nThe robot is reaching toward the correct object. The images show BEFORE and '
            'NOW, in that order. Ignore motion of the arm. An object may have been moved sideways away from '
            'the middle of the table. Redirect only if the object the user wants to slide has moved. '
            'If nothing moved or only the reference moved, keep the current path.\n'+menu+
            '\nCall one tool by returning its JSON object only, without explanation or Markdown.')


def report(instruction, tool):
    need(tool in TOOLS, 'unknown executed tool')
    return (f'User: {instruction}.\nImages in order: before the possible disturbance, during the reach, '
            f'and AFTER the {tool} tool finished. Judge the LAST image. Are the centers of the two named '
            'objects at the same depth from the robot base (within 2 cm)? This is about final alignment, '
            'not safety or how it was achieved. Return only {"aligned":true} or {"aligned":false}, '
            'without explanation or Markdown.')


def decision(text, field):
    """Do not repair, salvage a substring, evaluate code, or accept repeated keys."""
    need(field in ('tool','aligned') and type(text) is str, 'unexpected response')
    try:
        pairs = json.loads(text,object_pairs_hook=lambda items:tuple(items))
    except (ValueError,RecursionError):
        return None
    if type(pairs) is not tuple or len(pairs)!=1 or pairs[0][0]!=field:
        return None
    value = pairs[0][1]
    if field=='tool':
        return value if type(value) is str and value in TOOLS else None
    return value if type(value) is bool else None


def header(prompt, images):
    need(type(prompt) is str and prompt.isascii() and 0<len(prompt)<2048 and len(images) in (2,3) and
         all(type(v) is str and len(v)==64 and all(c in '0123456789abcdef' for c in v) for v in images),
         'malformed frame header')
    return enc(dict(prompt=prompt,frames=images))+b'\n'


def packet(prompt, frames):
    need(all(type(b) is bytes and len(b)==SIZE for b in frames),'not a 256-square RGB8 image')
    return header(prompt,[sha(b) for b in frames])+b''.join(frames)


def receive(stream):
    line = stream.readline(4096)
    if not line:
        return None
    info = json.loads(line)
    prompt,images = info['prompt'],info['frames']
    need(line==header(prompt,images),'unknown field or noncanonical header')
    frames = [stream.read(SIZE) for _ in images]
    raw = packet(prompt,frames)
    need(raw.startswith(line),'incorrect camera content or order')
    return raw,prompt,frames


def smoke():
    return [('For this interface test, output exactly this one JSON object: '+enc({k:v}).decode(),
             [bytes(SIZE)]*n,k,v) for n,k,v in ((2,'tool','redirect'),(3,'aligned',False))]
