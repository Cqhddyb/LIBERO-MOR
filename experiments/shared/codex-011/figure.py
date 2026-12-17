"""Optional static paper figure. Run after score.py diagnostic with Matplotlib."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

HERE = Path(__file__).resolve().parent
CELLS = ['original_A', 'original_B', 'swapped_A', 'swapped_B']
LABELS = [('e0', 'E0   Start'), ('e1', 'E1   Above target'), ('e2', 'E2   Lifted'), ('e3', 'E3   At basket'),
          ('hold', 'Hold   150 steps'), ('drop', 'Drop   150 steps'),
          ('hold_235', 'Hold   235 steps'), ('drop_235', 'Drop   235 steps')]
INK, MUTED = '#172B41', '#435C73'
SUCCESS, GRASP, MISS = '#097A72', '#E89B44', '#E1E8EF'


def main():
    with (HERE / 'diagnostic.csv').open(encoding='utf-8') as f:
        cases = {(r['model'], int(r['task']), r['cell'], int(r['init'])): r for r in csv.DictReader(f)}
    assert len(cases) == 96
    order = [(i, c, j) for i in range(3, 7) for c in CELLS for j in range(3)]
    xs = [k + .16*(k//3) + .7*(k//12) for k in range(48)]
    fig = plt.figure(figsize=(14, 8.4), facecolor='white')
    ax = fig.add_axes([.013, .018, .974, .96])
    ax.set_xlim(-9.9, 56.6)
    ax.set_ylim(29.35, -3.8)
    ax.axis('off')

    def text(x, y, label, size=10, color=INK, bold=False, align='left'):
        ax.text(x, y, label, fontsize=size, color=color, fontweight='bold' if bold else 'normal',
                ha=align, va='center', fontfamily='DejaVu Sans')

    def tile(x, y, status):
        ax.add_patch(Rectangle((x-.425, y-.425), .85, .85, facecolor=[MISS, GRASP, SUCCESS][status], lw=0))
        if status == 2:
            ax.plot(x, y, marker='o', ms=3.2, markeredgewidth=0, color='white')
        elif status == 1:
            ax.plot(x, y, marker='_', ms=5, color=INK, markeredgewidth=1.1)

    text(-9.25, -3, 'Placement after controlled handoffs and drops', 19, bold=True)
    text(-9.25, -1.86, '48 matched conditions per row   /   Each column follows one source task, layout, instruction and initial state.', 11, MUTED)
    for x, s, label in [(-8.8, 2, 'Placed and released'), (5.1, 1, 'Held target without final success'), (25.7, 0, 'No target grasp or final success')]:
        tile(x, -.4, s)
        text(x+.8, -.4, label, 10, MUTED)
    for k, label in enumerate(['Chocolate pudding', 'Cream cheese', 'Ketchup', 'Milk']):
        center = (xs[k*12] + xs[k*12+11])/2
        text(center, 1.35, label, 11.5, INK, True, 'center')
        for j, cell in enumerate(['O/A', 'O/B', 'S/A', 'S/B']):
            text(xs[k*12+j*3+1], 2.4, cell, 9.2, MUTED, False, 'center')
    text(55.55, 2.4, 'Placed', 10, MUTED, True, 'right')
    for m, (model, title) in enumerate([('smol', 'SmolVLA'), ('oft', 'OpenVLA-OFT')]):
        y0 = 3.65 + 10.55*m
        text(-9.25, y0-1.22, title, 13, INK, True)
        for k, (branch, label) in enumerate(LABELS):
            y = y0 + k + (.44 if k >= 4 else 0) + (.26 if k >= 6 else 0)
            text(-9.25, y, label, 10, MUTED)
            n = 0
            for x, key in zip(xs, order):
                r = cases[(model, *key)]
                success = int(r[branch+'_target_free_10'])
                tile(x, y, 2 if success else int(r[branch+'_held']))
                n += success
            text(55.55, y, f'{n}/48', 10, INK, True, 'right')
    text(-9.25, 23.35, 'Drop witness', 10, INK, True)
    count = 0
    for x, key in zip(xs, order):
        ok = int(cases[('smol', *key)]['witness_ok'])
        count += ok
        ax.plot(x, 23.35, marker='o' if ok else 'x', ms=4.4 if ok else 6, color=MUTED if ok else '#AD433B')
    text(55.55, 23.35, f'{count}/48', 10, INK, True, 'right')
    ax.plot([-9.25, 55.55], [24.38]*2, color=MISS, lw=1.1)
    for j, line in enumerate([
        'O and S denote original and swapped layouts. A and B denote the requested object. Each triplet shows initial states 0, 1 and 2.',
        'Success requires 10 final frames in the basket without finger contact on the target. Hold starts with the object already grasped.',
        'E0 to E3 share a 280-step total budget. Hold and Drop report autonomous steps. The final row marks successful controller recoveries',
        'after the drop with a dot. A cross indicates that the reference controller did not complete its 235-step recovery.'
    ]):
        text(-9.25, 25.32 + .93*j, line, 10.2, MUTED)
    fig.savefig(HERE / 'conditions.png', dpi=140, metadata={'Software': 'Matplotlib'})
    plt.close(fig)


if __name__ == '__main__':
    main()
