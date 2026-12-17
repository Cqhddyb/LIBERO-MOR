"""Static paired scientific figure for the diagnostic run. Optional Matplotlib dependency."""
from pathlib import Path
import math
from statistics import median

import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Patch

from verify14 import collect, MODELS

HERE = Path(__file__).resolve().parent
INK, SUB, TEAL, ORANGE, GRAY = '#172B41', '#44586B', '#087F73', '#C4522D', '#7F8D9C'


def series():
    paths = [HERE.parent / f'codex-0{i}' / 'diagnostic' for i in (14,13,12)]
    for model in MODELS:
        rows = collect('diagnostic', model, *paths, False)
        assert len(rows) == 48
        # Consecutive groups in each source task are layout + instruction, then initial state.
        ix = [task*12 + init*4 + cell for task in range(4) for cell in range(4) for init in range(3)]
        for offset in ('8','40'):
            def distance(i, key):
                p = rows[i][0]['paths'][key]['endpoints'][offset]
                return math.dist(p['hand'], p['target']) * 1000
            yield (model,offset), [distance(i,'C') - distance(i,'B') for i in ix]


def main():
    data = dict(series())
    fig = plt.figure(figsize=(13.6,7.8), facecolor='white')
    fig.text(.065,.94,'Effect of the first feedback after forced gripper opening',
             size=19, color=INK, weight='bold')
    fig.text(.065,.892,'Hand-to-target distance with substituted feedback minus distance with live feedback (mm)',
             size=12,color=SUB)
    fig.legend(handles=[Patch(color=c,label=label) for c,label in [(TEAL,'Closer with live feedback'),
               (ORANGE,'Farther with live feedback'),(GRAY,'Within 1 mm')]], loc='upper left',
               ncol=3,frameon=False,bbox_to_anchor=(.057,.874),fontsize=10.5,labelcolor=SUB)
    for col, model in enumerate(MODELS):
        left = .067 + col*.485
        title = 'SmolVLA' if col == 0 else 'OpenVLA-OFT'
        fig.text(left,.777,title,fontsize=15,color=INK,weight='bold')
        for row,offset in enumerate(('8','40')):
            y = .504 - row*.322
            ax = fig.add_axes([left,y,.418,.206])
            v = data[model,offset]
            limit = max(abs(x) for m in MODELS for x in data[m,offset])
            tick = max(10,math.ceil(limit/20)*10)
            ax.set_ylim(-.64*tick,2.12*tick)
            ax.set_yticks([-.5*tick,0,tick,2*tick])
            ax.set_xlim(-.65,47.65)
            for x in (11.5,23.5,35.5):
                ax.axvline(x,color='#C2CDDA',lw=.8,ls=':')
            ax.axhline(0,color=SUB,lw=.8)
            ax.set_axisbelow(True)
            ax.yaxis.grid(color='#E3E9EE',lw=.75)
            for i,z in enumerate(v):
                if abs(z)<=1:
                    ax.plot(i,z,'o',ms=3.7,color=GRAY)
                else:
                    ax.bar(i,z,color=TEAL if z>0 else ORANGE,width=.82)
                    if z < -1:
                        ax.plot(i,z,'v',color=ORANGE,ms=4,zorder=4)
            ax.set_xticks([5.5,17.5,29.5,41.5],['Choc. pudding','Cream cheese','Ketchup','Milk'])
            ax.tick_params(length=0,labelsize=9.5,colors=SUB,pad=5)
            for spine in ax.spines.values():
                spine.set_visible(False)
            label = '0.4 s' if row==0 else '2.0 s'
            fig.text(left, y+.224, label+' after replanning',size=11,weight='bold',color=INK)
            fig.text(left+.419,y+.224,f'{sum(x>1 for x in v)}/48 closer    Median {median(v):+.1f} mm',
                     size=10.5,ha='right',color=SUB)
    fig.text(.065,.082,'Each column follows the same condition across panels. Within a source task, each triplet contains three initial states.',
             color=SUB,size=10.5)
    fig.text(.065,.05,'Triplets run from original A and B to swapped A and B. The first replan occurs after 10 steps for SmolVLA and 8 for OFT.',
             color=SUB,size=10.5)
    fig.savefig(HERE / 'feedback.png',dpi=155)
    plt.close(fig)


if __name__ == '__main__':
    main()
