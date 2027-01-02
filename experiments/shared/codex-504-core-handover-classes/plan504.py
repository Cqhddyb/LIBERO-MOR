"""Public sources for the archived handover-class check. No private filenames in output."""
import inspect
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-486-core-request-transfer')]
import evidence486 as src
from evidence486 import a, history, need, pin, decode
import external_projection as external
import equivalence504 as project
import vla_diag_core_handovers as tool
import vla_diag_core_overlap as overlap

EXT = '18bd9dbf4eea0400acab71f7468aa215e7835be95550e07372f37002081043af'
MIDS = [*history.MODELS]
REF = 'external_03'


def inputs():
    eps, ledger, firsts = src.sources()
    need(eps == overlap.manifest(), 'unverified manifest')
    path = src.ORIGINAL/'external_core.json'
    need(a.sha(path) == EXT, 'external run changed')
    doc = decode(path.read_bytes())
    _, _, rows = external.unpack(doc)
    ids = [e['episode_id'] for e in eps]
    by_id = {r['episode_id']:r['handover_state_sha256'] for r in rows}
    ref = [by_id[i] for i in ids]
    need(ref == doc['handover_by_index'], 'external order')
    contracts = a.contracts()['models']
    masks = []
    for mid in MIDS:
        keys = {e['episode_id'] for e in a.applicable(eps, contracts[mid])}
        mask = ''.join('1' if k in keys else '0' for k in ids)
        need([x == '1' for x in mask] == [x != '-' for x in ledger[mid]['core']], 'NC')
        masks.append(mask)
    return eps, ledger, firsts, [MIDS, ids, tool.layouts(eps), masks, ref]


def validate(plan, columns):
    mids, ids, slots, bits, _ = plan
    need(mids == MIDS and len(ids) == 560 and len(columns) == 11, 'participant grid')
    masks = [[x == '1' for x in row] for row in bits] + [[True]*560]
    need(sum(sum(v) for v in masks[:-1]) == 5255, 'eligibility')
    tool.checked(slots, columns, masks)
    return dict(zip(mids+[REF], masks, strict=True))


def seal(columns):
    return dict(schema='core-classes-supplement-v1', manifest=a.MANIFEST_HASH, ledger=history.LEDGER,
                files=history.PROJECTION_SHA, external=EXT, order=MIDS+[REF], classes=columns)


def portable():
    # Only pure standard-library functions are needed at the archive site.
    return 'import re, hashlib, json\n' + '\n'.join(inspect.getsource(f) for f in
            (tool.require, tool.classes, project.unique, project.project))
