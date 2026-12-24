"""Assemble the pinned anonymous score-reconstruction package (no repo traversal)."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_paper_claims_and_repro import ROOT, check_release
from paper_release import assemble, read
from paper_replay import digest, encoded, require

PRIVATE = re.compile(r'(?i)(?:[a-z]:[\\/]|/(?:home|Users|data|mnt|scratch|tmp)/|\b(?:4090|5090|6000D|H20)-\d+'
                     r'|libero-mor|roboparty|junhanpro|codex[-_ ]?\d*|claude-\d+|gemini|github\.com|\.git/'
                     r'|\b(?:hf_|gh[pousr]_)[a-zA-Z0-9]{15,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b\S+@\S+\.\w+|\bssh\s)')


def screen(name, payload):
    path = PurePosixPath(name)
    require(path.as_posix() == name and not path.is_absolute() and '..' not in path.parts and '\\' not in name
            and path.suffix in ('.md','.txt','.json','.csv','.py','.tex','.bib'), 'not an allowed file: '+name)
    match = PRIVATE.search(name+'\n'+payload.decode('utf-8'))
    require(not match, 'possible identity, path or secret in '+name)


def bundle():
    check_release()
    _, data, scores, tex, claims = assemble()
    payload = {'data/'+k: v for k, v in data.items()}
    payload.update(tex)
    for k in ('paper/main.tex', 'paper/references.bib', 'paper/build_paper.py', 'scripts/paper_tables.py'):
        payload[k] = read(ROOT, k)
    payload.update({'README.md': read(ROOT, 'paper/REPRODUCE.md'),
                    'scripts/verify_paper_claims_and_repro.py': read(ROOT, 'scripts/paper_replay.py'),
                    'claim_to_artifact.json': encoded(claims), 'recomputed.json': encoded(scores)})
    manifest = dict(schema_version='vla-diag-score-package-v2', audit_status='PASS',
                    files=[dict(path=k, sha256=digest(v), bytes=len(v)) for k, v in sorted(payload.items())],
                    paper_bindings=claims, simulation_replay_included=False, human_review_certified=False)
    payload['MANIFEST.json'] = encoded(manifest)
    for name, b in payload.items():
        screen(name, b)
    return manifest, payload


def build(output_dir: Path, zip_path: Path | None = None):
    # Do not merge a previous release, or any files from the caller's working tree.
    if output_dir.is_symlink() or (output_dir.exists() and any(output_dir.iterdir())):
        raise ValueError('Use a fresh, empty output directory')
    if zip_path is not None:
        require(zip_path.suffix == '.zip' and not zip_path.is_symlink() and
                not zip_path.resolve().is_relative_to(output_dir.resolve()), 'choose a separate zip path')
    manifest, files = bundle()
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        dest = output_dir/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as f:
            f.write(data)
    if zip_path is not None:
        zip_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=zip_path.parent) as tmp:
            path = Path(tmp)/'candidate.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                for name, data in sorted(files.items()):
                    info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
            with zipfile.ZipFile(path) as archive:
                unpacked = Path(tmp)/'isolated'
                archive.extractall(unpacked)
            verify_extraction(unpacked)
            os.replace(path, zip_path)
    else:
        verify_extraction(output_dir)
    return manifest


def verify_extraction(root):
    subprocess.run([sys.executable, '-I', '-B', 'scripts/verify_paper_claims_and_repro.py'],
                   cwd=root, check=True, timeout=120)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, help='Optional fresh directory for an expanded copy.')
    parser.add_argument('--zip', type=Path, default=ROOT/'artifacts/vla_diag_anonymous_repro_v2.zip')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        result = build(args.output_dir or Path(tmp), args.zip)
    print(json.dumps(dict(status=result['audit_status'], files=len(result['files'])+1,
                          zip_sha256=digest(args.zip.read_bytes()))))


if __name__ == '__main__':
    main()
