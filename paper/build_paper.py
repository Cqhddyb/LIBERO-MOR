"""Build an anonymous review PDF from an unmodified, pinned conference archive."""
from pathlib import Path
import argparse
import hashlib
import re
import shutil
import subprocess
import zipfile

PAPER = Path(__file__).resolve().parent
STYLE_SHA = 'c0e73471172b87e63511fb402efa7aa705fe485942c206648d670304a63d8f31'


def build(style, out):
    if hashlib.sha256(style.read_bytes()).hexdigest() != STYLE_SHA:
        raise ValueError('Unexpected style release; check the conference update before changing the pin.')
    source = (PAPER/'main.tex').read_text(encoding='utf-8')
    for macro in ('icmlcorrespondingauthor', 'icmlaffiliation', 'printAffiliationsAndNotice'):
        if not re.search(r'^\\'+macro+r'\{', source, re.MULTILINE):
            raise ValueError('Missing conference metadata: '+macro)
    out.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(style) as z:
        for f in ('icml2027.sty', 'icml2027.bst', 'fancyhdr.sty', 'algorithm.sty', 'algorithmic.sty'):
            (out / f).write_bytes(z.read(f))
    for f in ('main.tex', 'references.bib'):
        shutil.copyfile(PAPER / f, out / f)
    (out / 'generated').mkdir(exist_ok=True)
    for f in (PAPER/'generated').glob('*.tex'):
        shutil.copyfile(f, out/'generated'/f.name)
    subprocess.run(['tectonic', '--keep-logs', '-k', 'main.tex'], cwd=out, check=True)
    log = (out/'main.log').read_text(encoding='utf-8', errors='replace')
    aux = (out/'main.aux').read_text(encoding='utf-8')
    page = re.search(r'\\newlabel\{endmain\}\{\{[^}]*\}\{(\d+)\}', aux)
    floats = re.findall(r'\\newlabel\{(?:fig:[^}]+|tab:(?:main|related|arms))\}\{\{[^}]*\}\{(\d+)\}', aux)
    if len(floats) != 8 or max(map(int, floats)) > 8:
        raise ValueError('Check all main figures and tables before the page limit')
    if not page or int(page[1]) > 8 or (out/'main.pdf').stat().st_size > 50_000_000:
        raise ValueError('Review page limit / main-body end marker / file size')
    if re.search(r'Overfull \\[hv]box|undefined (references|citations)|multiply defined|Missing character:', log):
        raise ValueError('Inspect overflows, missing glyphs, references or citations in main.log')
    print(f'Main body through page {page[1]}; review PDF: {out / "main.pdf"}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--style-zip', type=Path, default=PAPER/'build/icml2027.zip')
    args = parser.parse_args()
    build(args.style_zip, PAPER/'build')
