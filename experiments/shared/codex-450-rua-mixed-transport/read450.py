"""Offline readout for all three locked hybrid calibration arms. No actuator entry point."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import transport450 as study
from transport450 import HERE, canonical, digest, need, read

RELEASE = '8b5b60d995099c916f20a4bfb1ab6e23b2dcb207794621b3d62be73aa60b053e'
SUMMARY = '3357e853b6f92f3c85e37ebf6ed1101d152d2dfd39432a1956ee2112d5b63969'


def readout():
    cat = study.lift.catalog()
    order = read(study.ORDER)
    need(digest(order)==RELEASE and canonical(study.design(cat,order['controls']))==canonical(order), 'release changed')
    card = study.compare(cat,order)
    need(digest(card)==SUMMARY and canonical(read(HERE/'report.json'))==canonical(card), 'summary changed')
    frontier = read(HERE/'frontier.json')
    need(digest(frontier)=='f51aabe595d808c9ee4e1b14805fa474255eec9ab910fa7043413feabd86116f', 'wrong frontier')
    print('One development start, four requests per arm; not a model or generalization score.')
    print('arm  strict  tolerant  nominal  returns -> direct / again / end  loaded  camera draws / reused')
    rows = []
    for m in study.MODES:
        ev,r = study.public(cat,order,m)
        if m=='Q':
            need(digest(ev['units'][0])==frontier['verified'], 'first original changed')
        c,t = r['card'],r['transport']
        g = c['episodes']
        print(f"  {m}    {g['strict']}/4       {g['tolerant']}/4       {g['nominal20']}/4        {c['returned']} -> "
              f"{c['next_direct']} / {t['redelegated']} / {t['terminal']}              {c['loaded_takeovers']}       {t['captures']} / {t['hits']}")
        for j,item in enumerate(r['rows']):
            g = item['grade']
            # A direct read of the measured coordinates supplies the independent peak check.
            signals = ev['units'][j]['record']['signals']
            peak = max(0,max(s[4*(j//2)+2] for s in signals))
            need(peak==g['peak_um'] and item['role']==j, 'wrong object height')
            k = card['rows'][j][m]
            rows.append((item['meaning'][1],item['meaning'][2],m,k['changed_axes'],
                         k['peak_abs_prefix_error'],peak/1000,g['longest_hover'],g['strict']))
    print('\nobject | goal mm | arm | changed axes / 1680 | max cumulative command error | peak mm | hover ticks | strict')
    for obj,goal,m,n,err,peak,hover,strict in sorted(rows,key=lambda r:(r[0],r[1],study.MODES.index(r[2]))):
        print(f'{obj} | {goal} | {m} | {n} | {err:.6f} | {peak:.3f} | {hover} | {int(strict)}')
    print('Verified:',digest(card))


if __name__=='__main__':
    readout()
