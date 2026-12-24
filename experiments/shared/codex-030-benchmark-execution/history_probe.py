"""08d2: matched three-frame versus repeated-last development probes; no new physical trials."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

import numpy as np

import rule_controls as anchors
from history_capture import STEPS, sources
import vla_diag_history as history
from vla_diag_route import canonical, require, sha
from routing import QUESTIONS

SCHEMA = 'vla-diag-08d-history-v1'
PIN = 'c38fe28369b98f0205e4b5bdac4af8adc6514527c2ed417517fa113a4074dc21'
BLANK = 'gray'


def backgrounds(folder, refs):
    receipts = json.loads((folder/'receipts.json').read_bytes())
    require(set(receipts) == set(refs), 'Not all eight replays passed')
    images = {BLANK: anchors.rules.GRAY}
    for key, ref in sorted(refs.items()):
        src = folder/f'{key}.npy'
        require(not src.is_symlink() and src.stat().st_size < 1200000, 'Invalid history file')
        frames = np.load(src, allow_pickle=False)
        require(sha(frames.tobytes()) == receipts[key] and sha(frames[-1].tobytes()) == ref['rgb'], 'Replay drift')
        for mode in history.MODES:
            images[key+'/'+mode] = history.panels(frames, mode).tobytes()
    return images, receipts


def views(data):
    n = 256*256*3
    require(type(data) is bytes and len(data) == 2*n, 'Invalid panel pair')
    return [sha(data[:n]), sha(data[n:])]


def collect(agent, size, original, images, receipts, attest):
    vlm, paths, old = anchors.prior(size)
    require(sha(canonical(history.questions()).encode()) == PIN and canonical(agent.info) == canonical(vlm),
            'Changed inference protocol')

    def ask(q, instruction, data):
        payload = anchors.rules.packet(instruction, data)
        text = agent.query(payload)['text']
        require(type(text) is str and text == text.strip(), 'Unexpected worker reply format')
        return [q, sha(payload), text if text in history.valid(q) else 'REJECT', sha(text.encode())]

    controls = []
    for rgb in [anchors.GRAY, *sorted(paths)]:
        attest()
        require(sha(original[rgb]) == rgb, 'Changed control image')
        for q in history.ITEMS:
            row = ask(q, QUESTIONS[q], original[rgb])
            require(row == old[rgb, q], 'Failed original 08b3 control')
            controls.append(row)
    result = {}
    for key, data in sorted(images.items()):
        attest()
        result[key] = dict(views=views(data), calls=[ask(q, history.TEXT[q], data) for q in history.ITEMS])
        print('VERIFIED_PANEL', size, key, flush=True)
    attest()
    doc = dict(schema=SCHEMA, vlm=vlm, source=anchors.PINS[size], questions=PIN, controls=controls,
               histories=receipts, panels=result)
    verify(doc, size)
    return doc


def verify(doc, size):
    vlm, paths, old = anchors.prior(size)
    require(set(doc) == {'schema', 'vlm', 'source', 'questions', 'histories', 'controls', 'panels'} and
            doc['schema'] == SCHEMA and canonical(doc['vlm']) == canonical(vlm) and doc['source'] == anchors.PINS[size]
            and doc['questions'] == PIN == sha(canonical(history.questions()).encode()), 'Protocol drift')
    require(doc['controls'] == [old[k, q] for k in [anchors.GRAY, *sorted(paths)] for q in history.ITEMS],
            'Original call mismatch')
    sites, refs = sources()
    histories = doc['histories']
    require(set(histories) == set(sites) and all(map(anchors.digest, histories.values())), 'Invalid history set')
    panels = doc['panels']
    require(set(panels) == {BLANK, *(k+'/'+m for k in sites for m in history.MODES)}, 'Incomplete grid')
    require(panels[BLANK]['views'] == views(anchors.rules.GRAY), 'Missing gray control')
    calls, inverse, answers, observed = {}, {}, {}, {}
    for key, panel in panels.items():
        require(set(panel) == {'views', 'calls'} and len(panel['views']) == 2 and
                all(map(anchors.digest, panel['views'])) and [a[0] for a in panel['calls']] == list(history.ITEMS),
                'Invalid panel or question order')
        result = answers[key] = {}
        for q, request, answer, reply in panel['calls']:
            pair = (tuple(panel['views']), q)
            require(anchors.digest(request) and anchors.digest(reply) and calls.setdefault(pair, request) == request
                    and inverse.setdefault(request, pair) == pair, 'Nonidentical input mapping')
            if key == BLANK:
                require(request == sha(anchors.rules.packet(history.TEXT[q])), 'Gray question changed')
            allowed = history.valid(q)
            require((answer in allowed and reply == sha(answer.encode())) or
                    (answer == 'REJECT' and reply not in {sha(a.encode()) for a in allowed}), 'Bad reply')
            observed.setdefault(request, set()).add(reply)
            result[q] = answer
    # No trial identifiers, paired labels or this table are provided to the worker.
    rows, reduced, by_mode = {}, {}, {}
    for key, ref in refs.items():
        uid, case = key.rsplit('__', 1)
        item = rows.setdefault(uid, dict(id=uid))
        item[case] = dict(held=ref['spot']['contact'] == [3]*3,
                          **{m:answers[key+'/'+m] for m in history.MODES})
        for source, mode in ((ref['rgb'], 'repeat'), (histories[key], 'history')):
            v = panels[key+'/'+mode]['views']
            require(reduced.setdefault((mode, source), v) == v, 'Equal frames, unequal panels')
    for mode in history.MODES:
        v = {k:tuple(panels[k+'/'+mode]['views']) for k in sites}
        by_mode[mode] = dict(unique_pairs=len(set(v.values())),
                             unresolvable_changed_starts=sum(v[uid+'__clean'] == v[uid+'__slip'] and
                                 r['clean']['held'] != r['slip']['held'] for uid, r in rows.items()))
    same = [tuple(a == b for a, b in zip(*(panels[k+'/'+m]['views'] for m in history.MODES))) for k in sites]
    scores = history.score(list(rows.values()))
    require(scores['truth_changed'] == 3 and scores['truth_unchanged'] == 1, 'Truth changed')
    return dict(size=size, revision=vlm['revision'], replayed=len(histories), steps=list(STEPS),
                new_episodes=0, formal_pairs=0, controls=len(doc['controls']), calls=3*len(panels),
                distinct_inputs=len(observed), conflicting_inputs=sum(len(v) != 1 for v in observed.values()),
                gray=answers[BLANK], same_views=dict(external=sum(x for x, _ in same), wrist=sum(y for _, y in same),
                both=sum(all(x) for x in same)), diversity=by_mode, scores=scores)


def compare(two, eight):
    results = [verify(doc, size) for doc, size in zip((two, eight), ('2b', '8b'))]
    require(two['histories'] == eight['histories'], 'Different replays')
    for key, a in two['panels'].items():
        b = eight['panels'][key]
        require(a['views'] == b['views'] and [r[:2] for r in a['calls']] == [r[:2] for r in b['calls']],
                'Different camera or question inputs')
    return results


def run(args):
    from route_split import upper, smi
    require(not args.out.exists() and shutil.disk_usage(args.out.parent).free >= 100*(1 << 30), 'Output or space')
    original = anchors.input_frames(args.source)
    images, receipts = backgrounds(args.frames, sources()[1])
    with anchors.device(1), upper(1, args.python, args.size, args.checkpoint) as agent:
        def attest():
            pids = smi('-i', '1', '--query-compute-apps=pid', '--format=csv,noheader')
            require(pids == str(agent.proc.pid), 'Unexpected occupancy')
        doc = collect(agent, args.size, original, images, receipts, attest)
    with args.out.open('x', encoding='utf8', newline='\n') as f:
        f.write(canonical(doc)+'\n')
    print('AUDITED', args.size, sha(args.out.read_bytes()), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    r = sub.add_parser('run')
    r.add_argument('--size', choices=anchors.PINS, required=True)
    for name in ('source', 'frames', 'out', 'checkpoint', 'python'):
        r.add_argument('--'+name, type=Path, required=True)
    sub.add_parser('verify').add_argument('--folder', type=Path, default=anchors.HERE)
    args = p.parse_args()
    if args.command == 'run':
        run(args)
    else:
        data = [json.loads((args.folder/f'history_{s}.json').read_bytes()) for s in anchors.PINS]
        print(json.dumps(compare(*data), sort_keys=True, indent=2, allow_nan=False))
