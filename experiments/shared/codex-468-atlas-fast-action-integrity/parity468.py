"""Compare exact token streams across pinned CPU or deployment tokenizer builds."""
from pathlib import Path
import argparse
import hashlib
import json
import sys

import numpy as np
import sentencepiece

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from prompts468 import read, fixed, check, methods, TOKENIZER, SimpleNamespace
from vla_diag_pi0_fast_chunk import source_record

SENTINELS = ['Task: move the small block, State: 128 128 128 128 128 128 128 128;\n',
             'Task: insert a tool, State: 0 -1 59 119 222 255 22 11;\n','Action: ']


def digest(x):
    return hashlib.sha256(json.dumps(x, separators=(',', ':')).encode()).hexdigest()


def trace(src, assets, full):
    queries = read(full, 'full')
    doc = source_record(HERE/'sources.json')
    model = fixed(assets/'paligemma_tokenizer.model', doc['paligemma'])
    pal = sentencepiece.SentencePieceProcessor(model_proto=model)
    tok = methods(fixed(src/'src/openpi/models/tokenizer.py', TOKENIZER, True),
                  ['FASTTokenizer.tokenize'])['tokenize']
    instance = SimpleNamespace(_max_len=180, _paligemma_tokenizer=pal)
    states = [np.zeros(8), np.full(8, -2.), np.full(8, 2.), np.linspace(-.99, .99, 8)]
    evidence = []
    for state in states:
        for text in queries.values():
            ids, mask, autoregressive, loss = tok(instance, text, state, None)
            check(0 < mask.sum() < 180 and all(len(v) == 180 for v in (ids, mask, autoregressive, loss)),
                  'incomplete encoding')
            evidence.append([v.tolist() for v in (ids, mask, autoregressive, loss)])
    return dict(sentinel=digest([pal.encode(t, add_bos=True) for t in SENTINELS]),
                encodings=len(evidence), stream=digest(evidence))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('openpi', 'assets', 'full'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    out = trace(args.openpi, args.assets, args.full)
    print(sentencepiece.__version__, out)
