"""Run 359 against the exact public Git checkouts, on a connected local socket only."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import closing
from hashlib import sha256
import importlib
import json
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import types

from session359 import (CASES, INSTRUCTION, PIN, PUBLIC, SUB, Session, archive106, commands,
                        digest, live, need, preflight)

BASE = 'plugin.RoboRSIBench'
POLICY = 'policy/aspire'
SOURCES = {
    BASE + '.core.interface.wire': 'core/interface/wire.py',
    BASE + '.policy.base_policy': 'policy/base_policy/__init__.py',
    BASE + '.policy.aspire.policy': POLICY + '/policy.py',
    **{'aspire_runtime.'+name: POLICY + '/aspire_runtime/' + name + '.py' for name in
       ('worker', 'program', 'motion', 'scene', 'bridge', 'memory', 'embodiment', 'navigation')},
    **{'cap_harness.'+name: POLICY + '/upstream/src/cap_harness/' + name + '.py'
       for name in ('api', 'contracts', 'registry', 'runtime')},
}


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], timeout=30)


def check_sources(root):
    need(sys.version_info[:2] == (3, 12), 'Use CPython 3.12')
    tree = root / POLICY
    sub = tree / 'upstream'
    for repo, rev in ((root, PIN), (sub, SUB)):
        need(git(repo, 'rev-parse', 'HEAD').decode().strip() == rev, 'repository pin')
        need(not git(repo, 'status', '--porcelain', '--ignored', '--untracked-files=all'), 'dirty checkout')
    need(git(root, 'rev-parse', 'HEAD:policy/aspire/upstream').decode().strip() == SUB, 'gitlink')
    raw = preflight.inspect_policy_root(tree)
    preflight.validate_receipt(raw)
    need(raw['status'] == 'passed' and raw['official_upstream']['match'], '049 failed')
    public = {k: v for k, v in raw.items() if k not in ('policy_root', 'receipt_sha256')}
    sources = {}
    for name in SOURCES.values():
        path = root / name
        repo = sub if path.is_relative_to(sub) else root
        need(path.resolve() == path and path.read_bytes() == git(repo, 'show', 'HEAD:' +
             path.relative_to(repo).as_posix()), 'require LF source: ' + name)
        sources[name] = digest(path.read_bytes())
    return dict(roborsi=PIN, aspire=SUB, raw049=raw['receipt_sha256'], public049=digest(public),
                manifest049=raw['manifest']['manifest_sha256'], imports=sources,
                archive106=archive106.CANONICAL, trace052=archive106.PIN)


def load_wire(root):
    for name, folder in [('plugin', root.parent), (BASE, root), (BASE+'.policy', root/'policy'),
                         (BASE+'.policy.aspire', root/POLICY), (BASE+'.core', root/'core'),
                         (BASE+'.core.interface', root/'core/interface')]:
        ns = types.ModuleType(name)
        ns.__path__ = [str(folder)]
        sys.modules[name] = ns
    return importlib.import_module(BASE+'.core.interface.wire')


def guard(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto', 'subprocess.Popen', 'os.system'):
        raise RuntimeError('No external RPC or service in 359')


async def interact(sock, root, imports):
    sys.addaudithook(guard)
    wire = load_wire(root)
    base = importlib.import_module(BASE+'.policy.base_policy')
    policy = importlib.import_module(BASE+'.policy.aspire.policy').Policy
    for name, path in SOURCES.items():
        imported = Path(sys.modules[name].__file__).resolve()
        need(imported == root / path and digest(imported.read_bytes()) == imports[path], 'wrong import ' + name)
    need(issubclass(policy, base.BasePolicy) and base.PolicyClient is wire.PolicyClient, 'wrong client')
    config = {'params': {'max_seeds': 1, 'wall_seconds': 60, 'program_seconds': 30}}
    if sys.platform != 'win32':
        return await base.run_policy(policy, connection=sock, policy_config=config)
    # No asyncio.open_unix_connection on Windows. Only the stream constructor differs.
    reader, writer = await asyncio.open_connection(sock=sock)
    api = wire.PolicyClient(reader, writer, policy_config=config)
    try:
        worker = policy(api)
        need(await worker.handshake() == tuple(PUBLIC), 'handshake keys')
        await worker.interact()
    finally:
        await api.close()


def child(sock, workspace, root, imports):
    os.chdir(workspace)
    for key in list(os.environ):
        if key.upper() not in {'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PATH', 'SYSTEMDRIVE', 'LANG'}:
            del os.environ[key]
    os.environ.update(CUDA_VISIBLE_DEVICES='', HOME=str(workspace), USERPROFILE=str(workspace),
                      OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    sys.dont_write_bytecode = True
    with closing(sock):
        asyncio.run(interact(sock, root, imports))


async def serve(wire, sock, session):
    reader, writer = await asyncio.open_connection(sock=sock)
    try:
        await wire.send(writer, {'session': {'phase': session.phase, 'robot': 'left', 'policy_available_keys': PUBLIC}})
        ids = set()
        while True:
            try:
                msg, images = await wire.receive(reader)
            except asyncio.IncompleteReadError as exc:
                need(not exc.partial and session.closed, 'unexpected disconnect')
                break
            need(set(msg) == {'id', 'args', 'tool'} and msg['id'] not in ids and len(ids) < 1000, 'RPC envelope')
            ids.add(msg['id'])
            result, media = session.dispatch(msg['tool'], msg['args'], images)
            await wire.send(writer, {'id': msg['id'], 'result': result}, media)
    finally:
        writer.close()
        await writer.wait_closed()


def run_case(wire, root, source, folder, session):
    parent, remote = socket.socketpair()
    with closing(parent), closing(remote):
        proc = mp.get_context('spawn').Process(target=child, args=(remote, folder, root, source['imports']))
        proc.start()
        remote.close()
        try:
            asyncio.run(asyncio.wait_for(serve(wire, parent, session), 90))
        finally:
            parent.close()
            proc.join(5)
            if proc.is_alive():
                proc.terminate()
                proc.join()
        need(proc.exitcode == 0, 'worker process failed')
    return session.receipt()


def skills(folder):
    behavior = folder / 'skills/behavior'
    names = ['search.md', 'navigation.md', 'mobile-grasp.md', 'time-budget.md', 'isaac-operations.md']
    paths = [behavior / 'skill-library' / name for name in names]
    manifest = behavior / 'frozen-manifest.sha256'
    need({p for p in (folder/'skills').rglob('*') if p.is_file()} == set(paths+[manifest]), 'extra skill')
    lines = ''.join(f'{digest(p.read_bytes())}  {p.name}\n' for p in paths)
    need(manifest.read_text(encoding='utf-8') == lines, 'unsealed skills')
    contents = {str(p.relative_to(folder)): p.read_text(encoding='utf-8') for p in paths}
    return dict(files=len(names), manifest=digest(lines.encode()),
                library=sha256(json.dumps(contents, sort_keys=True).encode()).hexdigest())


def run(root):
    source = check_sources(root)
    wire = load_wire(root)
    rows = commands()
    results = []
    with tempfile.TemporaryDirectory(prefix='wire359-') as tmp:
        for case in CASES:
            folder = Path(tmp)/case
            (folder/'prompts').mkdir(parents=True)
            for name in ('protocol', 'instruction', 'environments', 'embodiments', 'sensors'):
                (folder/'prompts'/f'{name}.md').write_text(INSTRUCTION+'\n', encoding='utf-8')
            if case != 'practice':
                shutil.copytree(Path(tmp)/'practice/skills', folder/'skills')
                need(skills(folder) == frozen, 'Exam input not frozen')
            session = Session(case, rows, source['manifest049'])
            result = run_case(wire, root, source, folder, session)
            if case == 'practice':
                frozen = skills(folder)
            need(skills(folder) == frozen, 'skill mutation')
            result['skills'] = frozen
            results.append(result)
            print(case, result['counts'], 'remaining:', result['remaining'], flush=True)
    need(source == check_sources(root), 'checkout changed')
    return dict(protocol='codex-359-aspire-wire-v1', source=source, sessions=results,
                runner='connected-windows' if sys.platform == 'win32' else 'run_policy-unix',
                python=sys.version.split()[0], score_boundary=live.SCORE_BOUNDARY,
                physical_actions=0, real_inference=0, vision_service_calls=0, sealed_holdout_touched=False)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--checkout', required=True, type=Path)
    ap.add_argument('--output', required=True, type=Path)
    args = ap.parse_args()
    need(not args.output.exists(), 'refuse overwrite')
    doc = run(args.checkout.resolve(strict=True))
    doc['sha256'] = digest(doc)
    from verify359 import verify
    print(verify(doc))
    with args.output.open('xb') as f:
        f.write(live.encode(doc) + b'\n')
