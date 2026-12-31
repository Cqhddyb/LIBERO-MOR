"""Media enrollment and generated-text verification, without importing a model."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = HERE.parent/'codex-369-rua-alignment-authority'
sys.path[:0] = [str(HERE),str(BASE)]
import wire379 as wire
from wire379 import enc, need, sha, decision, CAP
from brain369 import STACK, MODEL


def code():
    return [sha((folder/name).read_bytes().replace(b'\r\n',b'\n')) for folder,name in (
        (HERE,'brain379.py'),(HERE,'wire379.py'),(BASE,'brain369.py'),(BASE,'policy369.py'))]


def valid(v):
    return type(v) is str and len(v)==64 and all(c in '0123456789abcdef' for c in v)


def generation(row,prompt,images,field):
    need(set(row)=={'input_tokens','length','generated','text','prompt','images'} and
         valid(row['input_tokens']) and type(row['length']) is int and 0<row['length']<4096 and
         row['prompt']==sha(prompt.encode()) and row['images']==images and type(row['generated']) is list and
         0<len(row['generated'])<=CAP and all(type(k) is int and 0<=k<200000 for k in row['generated']),
         'incorrect generation or delivery receipt')
    return decision(row['text'],field)


def enroll(row):
    checks = row['checks']
    want = dict(protocol='two-turn-generative-v1',checks=checks,stack=STACK,snapshot=MODEL,cap=CAP,code=code())
    need(enc(row)==enc(want) and len(checks)==4 and enc(checks[:2])==enc(checks[2:]),'enrollment drift')
    for r,(prompt,frames,field,v) in zip(checks,wire.smoke()*2,strict=True):
        need(generation(r,prompt,[sha(b) for b in frames],field)==v,'black image control')
    return sha(enc(row))
