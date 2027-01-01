"""Exercise the pinned upstream codec on artificial token sequences, CPU only."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / 'scripts'))
from vla_diag_fast_integrity import ObservedDecoder, check


SOURCES = '7e9bceeba4d17c0323356aba795937a2906a0fc18d8a39ea185bc96e02aec27c'
TOKENIZER = '965be8b3c393a6811875bbc32da9e01a5d01cc2f87802de801cf7293e049748c'
TRANSFORMS = 'a1b94e9e72849a18834778f229c6bb389a495eb7fbe0aa800edea728b9424ff4'


def fixed(path, sha, source=False):
    check(path.is_file() and not path.is_symlink() and path.stat().st_size < 6000000, 'expected small file')
    data = path.read_bytes()
    if source:
        data = data.replace(b'\r\n', b'\n')
    check(hashlib.sha256(data).hexdigest() == sha, 'different file: ' + path.name)
    return data


def methods(data, names):
    # Select unmodified function bodies from the two SHA-pinned OpenPI files.
    # Do not import OpenPI, its training stack, JAX or a simulator for this audit.
    tree = ast.parse(data)
    selected = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, ast.FunctionDef):
                    selected[node.name + '.' + item.name] = item
        elif isinstance(node, ast.FunctionDef):
            selected[node.name] = node
    functions = [selected[name] for name in names]
    check(len(set(f.name for f in functions)) == len(names), 'ambiguous method')
    scope = {'np': np}
    exec(compile(ast.Module(body=functions, type_ignores=[]), '<pinned-openpi>', 'exec'), scope)
    return {fn.name: scope[fn.name] for fn in functions}


def setup(src, assets):
    check(__debug__, 'upstream FAST uses assertions; do not run optimized Python')
    check(os.environ.get('HF_HUB_OFFLINE') == os.environ.get('TRANSFORMERS_OFFLINE') == '1', 'offline only')
    manifest = json.loads((HERE/'sources.json').read_bytes())
    check(hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
          == SOURCES, 'unrecognized manifest')
    fast = {k: fixed(assets/k, v) for k, v in manifest['fast'].items()}
    norm_sha = next(x['sha256'] for x in manifest['objects'] if x['path'].endswith('/norm_stats.json'))
    norm = json.loads(fixed(assets/'assets_physical-intelligence_libero_norm_stats.json', norm_sha))['norm_stats']
    pal = fixed(assets/'paligemma_tokenizer.model', manifest['paligemma'])
    policy = src/'src/openpi'
    decode = methods(fixed(policy/'models/tokenizer.py', TOKENIZER, True),
                     ['FASTTokenizer.extract_actions', 'FASTTokenizer._act_tokens_to_paligemma_tokens'])
    transforms = methods(fixed(policy/'transforms.py', TRANSFORMS, True),
                         ['Normalize._normalize', 'Unnormalize._unnormalize', 'AbsoluteActions.__call__',
                          'pad_to_dim', 'make_bool_mask'])
    import sentencepiece
    from transformers import PreTrainedTokenizerFast
    from tokenizers import Tokenizer
    processor = {'__name__': 'pinned_action_processor'}
    exec(compile(fast['processing_action_tokenizer.py'], '<pinned-fast>', 'exec', dont_inherit=True), processor)
    cfg = json.loads(fast['processor_config.json'])
    bpe = PreTrainedTokenizerFast(tokenizer_object=Tokenizer.from_str(fast['tokenizer.json'].decode()),
                                  clean_up_tokenization_spaces=json.loads(fast['tokenizer_config.json'])[
                                      'clean_up_tokenization_spaces'])
    tokenizer = type('FAST', (), decode)()
    tokenizer._fast_skip_tokens = 128
    tokenizer._paligemma_tokenizer = sentencepiece.SentencePieceProcessor(model_proto=pal)
    tokenizer._fast_tokenizer = processor['UniversalActionProcessor'](
        bpe, **{k: cfg[k] for k in ['scale', 'min_token', 'vocab_size', 'action_dim', 'time_horizon']})
    stats = {k: SimpleNamespace(mean=np.array(v['mean']), std=np.array(v['std'])) for k, v in norm.items()}
    return tokenizer, stats, transforms


def samples(tokenizer):
    pg, fast = tokenizer._paligemma_tokenizer, tokenizer._fast_tokenizer
    zero = np.zeros((10, 7), dtype=np.float32)
    for label, x in [('zero', zero), ('moderate', zero + .25), ('large', zero + 5.)]:
        ids = fast(x)[0]
        encoded = tokenizer._act_tokens_to_paligemma_tokens(ids).tolist()
        yield label, pg.encode('Action: ') + encoded + pg.encode('|', add_eos=True)
    yield 'no_header', pg.encode('unstructured', add_eos=True)
    yield 'empty', pg.encode('Action: |', add_eos=True)
    short = fast.bpe_tokenizer(chr(-fast.min_token))['input_ids']
    yield 'short', pg.encode('Action: ') + tokenizer._act_tokens_to_paligemma_tokens(short).tolist() + pg.encode('|')


def commands(normalized, state, stats, ops):
    # Recreate the SDK's state round trip across the JAX float32 boundary.
    s = ops['_normalize'](None, state, stats['state']).astype(np.float32)
    out = dict(state=ops['_unnormalize'](None, s, stats['state']),
               actions=ops['_unnormalize'](None, normalized, stats['actions']))
    obj = SimpleNamespace(mask=ops['make_bool_mask'](6, -1))
    return ops['__call__'](obj, out)['actions'].astype(np.float32)


def exercise(src, assets):
    decoder, stats, ops = setup(src, assets)
    audit = ObservedDecoder(decoder)
    groups = list(samples(decoder))
    rows = []
    for i, distance in enumerate([0., .5, 4.]):
        state = (stats['state'].mean + distance * stats['state'].std).astype(np.float32)
        for name, tokens in groups:
            ids = np.asarray(tokens, dtype=np.int32)
            with redirect_stdout(io.StringIO()):
                reference = decoder.extract_actions(ids.copy(), 10, 7)
            raw = commands(reference, state, stats, ops)
            normalized = audit.extract_actions(ids.copy(), 10, 7)
            check(reference.dtype == normalized.dtype and reference.tobytes() == normalized.tobytes(),
                  'normalized values changed')
            under_test = commands(normalized, state, stats, ops)
            sent, event = audit.finish(under_test)
            check(raw.tobytes() == under_test.tobytes() and sent.tobytes() == np.clip(raw, -1., 1.).tobytes(),
                  'observer changed actions')
            rows.append(dict(state=i, case=name, **event))
    for i in range(3):
        group = {x['case']: x for x in rows if x['state'] == i}
        for name, count, status in [('zero', 70, 'decoded'), ('moderate', 70, 'decoded'),
                                    ('large', 70, 'decoded'), ('no_header', None, 'missing_header'),
                                    ('empty', 0, 'coefficient_count'), ('short', 1, 'coefficient_count')]:
            row = group[name]
            check((row['status'], row['coefficients']) == (status, count), 'different decoder branch')
            check(row['normalized_zero'] == (name not in ('moderate', 'large')), 'unexpected decoded value')
    return dict(schema='atlas-fast-codec-1', sources=SOURCES, real_policy_calls=0, physical_trials=0,
                paired_checks=len(rows), statuses=dict(Counter(x['status'] for x in rows)), rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--openpi', type=Path, required=True)
    parser.add_argument('--assets', type=Path, required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--out', type=Path)
    group.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    result = exercise(args.openpi, args.assets)
    data = (json.dumps(result, sort_keys=True, indent=2) + '\n').encode()
    if args.verify:
        check(json.loads((HERE/'calibration.json').read_bytes()) == result, 'different calibration')
    if args.out:
        with args.out.open('xb') as f:
            f.write(data)
    print(result['paired_checks'], result['statuses'], hashlib.sha256(data).hexdigest())
    for x in result['rows']:
        print(x['state'], x['case'], x['status'], x['coefficients'], x['normalized_zero'],
              x['sent_sha256'][:10], x['nonzero_ticks'], x['ticks_clipped'], x['nonzero_grip_ticks'])


if __name__ == '__main__':
    main()
