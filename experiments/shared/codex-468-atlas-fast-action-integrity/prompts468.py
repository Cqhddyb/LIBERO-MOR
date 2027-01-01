"""Read only authenticated public instructions; no actual task observation, action or model."""
from pathlib import Path
import json
import sys
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from codec468 import fixed, methods, setup, TOKENIZER, check
from vla_diag_pi0_fast_chunk import processor_factory, source_record
import vla_diag_atlas_entry as entry


def read(root, part):
    pilot = part == 'pilot'
    index = json.loads(fixed(root/'index.json', entry.PILOT if pilot else entry.FULL))
    rows = {}
    for i, item in enumerate(index['entries']):
        check(item['path'] == f'{i:04}', 'different order')
        task = json.loads(fixed(root/item['path']/'request.json', item['record']))['task']
        key = item['request']
        check(key not in rows and task['request_id'] == key, 'different task')
        rows[key] = task['instruction']
    check(len(rows) == (12 if pilot else 410), 'missing rows')
    return rows


def exercise(src, assets, full, pilot):
    queries, subset = read(full, 'full'), read(pilot, 'pilot')
    check(subset.items() <= queries.items(), 'pilot is not inside the panel')
    decoder, _, _ = setup(src, assets)
    tok = methods(fixed(src/'src/openpi/models/tokenizer.py', TOKENIZER, True),
                  ['FASTTokenizer.tokenize'])['tokenize']
    # The same fixed processor factory is used when the model is eventually authorized.
    doc = source_record(HERE/'sources.json')
    candidate = processor_factory(assets, doc)(doc['fast_repo'], trust_remote_code=True)
    coeffs = np.arange(70, dtype=np.float32).reshape(10, 7)/35. - 1.
    left, right = decoder._fast_tokenizer, candidate
    check(left(coeffs) == right(coeffs) and left.decode(left(coeffs)).tobytes() == right.decode(right(coeffs)).tobytes(),
          'processor mismatch')
    pal = decoder._paligemma_tokenizer
    instance = SimpleNamespace(_max_len=180, _paligemma_tokenizer=pal)
    states = [np.zeros(8), np.full(8, -2.), np.full(8, 2.), np.linspace(-.99, .99, 8)]
    texts = set(queries.values())
    lengths, counts = [], []
    for state in states:
        streams = set()
        for text in queries.values():
            ids, mask, autoregressive, loss = tok(instance, text, state, None)
            check(len(ids) == len(mask) == len(autoregressive) == len(loss) == 180 and
                  np.all(mask[:mask.sum()]) and not np.any(autoregressive) and not np.any(loss), 'prefix format')
            # Test against an independent unpadded expression, not a 180-token length cap.
            bins = np.floor((state + 1) * 128).clip(-1, 255).astype(int)
            prompt = text.lower().strip().replace('_', ' ')
            padded = 'Task: ' + prompt + ', State: ' + ' '.join(map(str, bins)) + ';\n'
            expect = pal.encode(padded, add_bos=True)
            check(len(expect) < 180 and ids[mask].tolist() == expect, 'changed or truncated prefix')
            lengths.append(len(expect))
            streams.add(tuple(expect))
        counts.append(len(streams))
        check(len(streams) == len(texts), 'distinct prompts became indistinguishable')
    return dict(kind='cpu-fast-tokenizer-only', full=entry.FULL, pilot=entry.PILOT,
                requests=len(queries), pilot_included=len(subset), distinct_texts=len(texts),
                synthetic_state_patterns=len(states), encodings=len(lengths),
                distinct_per_pattern=counts, min_tokens=min(lengths), max_tokens=max(lengths),
                prefix_budget=180, truncated=0, real_policy_calls=0, score=None)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('openpi', 'assets', 'full', 'pilot'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--save', action='store_true')
    args = parser.parse_args()
    result = exercise(args.openpi, args.assets.resolve(), args.full, args.pilot)
    path = HERE/'prompts.json'
    if args.save:
        with path.open('xb') as f:
            f.write((json.dumps(result, sort_keys=True, indent=2) + '\n').encode())
    check(result == json.loads(path.read_bytes()), 'different prefix audit')
    print(result)
