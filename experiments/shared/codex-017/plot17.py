"""Optional paper figure. The public replay checks do not require matplotlib."""
import csv
from pathlib import Path
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.ticker import FuncFormatter

root = Path(__file__).resolve().parent / 'diagnostic'
with (root/'sweep.csv').open(encoding='utf8') as f:
    rows = list(csv.DictReader(f))
x = [int(r['physical']) for r in rows]
assert x == list(range(280,346)) and all(r['smol_n']==r['oft_n']=='48' for r in rows)
ink, muted = '#152d42','#4d6374'
fig, ax = plt.subplots(figsize=(9,4.6))
fig.subplots_adjust(left=.09, right=.82, top=.78, bottom=.19)
fig.text(.08,.90,'Success gap by scoring time after a grasped-object handoff',
         fontsize=15,weight='bold',color=ink)
fig.text(.08,.837,'OpenVLA-OFT minus SmolVLA   /   48 matched conditions per policy   /   10-step window',
         fontsize=10.5,color=muted)
ax.set_xlim(280,345)
ax.set_ylim(-3.6,15.6)
ax.set_xticks([280,290,300,310,320,330,340,345])
ax.set_yticks([-2,0,3,6,9,12,15])
ax.yaxis.set_major_formatter(FuncFormatter(lambda v,_: f'{v:+.0f}' if v else '0'))
ax.tick_params(length=0, pad=7, colors=muted)
ax.grid(axis='y',color='#dde6eb',lw=.75)
ax.axhline(0,color=ink,lw=1.15)
ax.set_xlabel('Physical step  (110-step prefix included)',labelpad=12,color=muted,fontsize=10.5)
ax.spines[:].set_visible(False)
for key,label,color,marker in [('strict','Strict','#3856ae','o'),('relaxed','Basket allowed','#a64d07','s')]:
    y = [int(r['oft_minus_smol_'+key]) for r in rows]
    ax.step(x,y,where='mid',lw=2.25,color=color)
    ax.plot(x[::5],y[::5],linestyle='none',marker=marker,ms=4.5,color=color,clip_on=False)
    ax.annotate(label+'\n'+f'{y[-1]:+d} successes',xy=(345,y[-1]),xytext=(9,0),textcoords='offset points',
                fontsize=10.5,color=color,weight='bold',va='center')
fig.savefig(root/'sweep.png',dpi=180,facecolor='white')
