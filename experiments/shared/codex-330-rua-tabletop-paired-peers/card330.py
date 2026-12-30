"""One offline comparison page, rebuilt only after rechecking both independent pilots."""
import argparse
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parent))
from pairs330 import compare, big, pin, need

INK = '#112c3f'
MUTED = '#475e6b'
EDGE = '#d0dcdf'
SMALL = '#3659a8'
LARGE = '#007565'
PALE = '#e4ecee'


def svg(doc):
    need(doc['schema']=='rua-cpu-supervisors-paired-v1' and doc['direction']==['2B','8B'] and
         doc['positions']==16 and doc['resets']==4,'wrong comparison')
    rows = doc['position_pairs']
    switches = doc['same_instruction_required']
    labels = [('location_correct','Locate A'),('intent_correct','Read the goal for A'),
              ('first_ok','Choose wait or retry'),('second_ok','Choose B destination'),
              ('strict','Strict placement'),('low_impact','Low impact'),('witnessed','Transport witnessed')]
    root = ET.Element('svg',xmlns='http://www.w3.org/2000/svg',width='1320',height='1050',
                      viewBox='0 0 1320 1050',role='img',**{'aria-labelledby':'title desc'})
    ET.SubElement(root,'title',id='title').text = 'Four-table pilot: Qwen3-VL 2B and 8B supervisors'
    ET.SubElement(root,'desc',id='desc').text = '2B then 8B, counts over 16 positions. '+ '; '.join(
        f"{caption}: {rows[k]['small']} and {rows[k]['large']}" for k,caption in labels)

    def box(x,y,w,h,color,r=0):
        ET.SubElement(root,'rect',x=str(x),y=str(y),width=str(w),height=str(h),fill=color,rx=str(r))

    def text(x,y,value,size=18,color=INK,bold=False,anchor='start'):
        opts = {'font-family':'Arial, sans-serif','font-size':str(size),'font-weight':'700' if bold else '400',
                'text-anchor':anchor}
        ET.SubElement(root,'text',x=str(x),y=str(y),fill=color,**opts).text = str(value)

    def score(x,y,item):
        n = item['n']
        need(n==sum(item[k] for k in ('both','gain','loss','neither')) and
             all(item[k]==item['both']+item[other] for k,other in [('small','loss'),('large','gain')]),
             'inconsistent changes')
        for off,k,c in [(0,'small',SMALL),(105,'large',LARGE)]:
            text(x+off,y,f"{item[k]} / {n}" if n else 'N/A',20,c,True,'middle')

    box(0,0,1320,1050,'#f4f7f7')
    box(0,0,1320,144,INK)
    box(45,28,8,91,'#72d6be')
    text(74,48,'VLA-DIAG     /     RUA     /     DEVELOPMENT PILOT',16,'#96e2cf',True)
    text(74,89,'What happens after the first hand-back?',35,'white',True)
    text(74,121,'Qwen3-VL Instruct   ·   4 resets × 2 first deliveries × 2 instructions   ·   1 object pair',19,'#e3edf1')
    text(1265,70,'Fixed skills',22,'white',True,'end')
    text(1265,104,'Same CPU profile',17,'#96e2cf',False,'end')
    box(38,171,733,491,'white',15)
    box(793,171,489,491,'white',15)
    text(62,210,'Correct decisions and physical finishes',24,INK,True)
    text(62,241,'All 16 starts, including early stops. Rows are not additive.',17,MUTED)
    for x,k,c in [(498,'2B',SMALL),(603,'8B',LARGE),(704,'Gained / lost',MUTED)]:
        text(x,282,k,16,c,True,'middle')
    for j,(k,caption) in enumerate(labels):
        r = rows[k]
        y = 323+44*j+(24 if j>=4 else 0)
        need(r['n']==16,'different denominators')
        if j==4:
            box(62,y-40,684,1,EDGE)
        text(62,y,caption,18,INK,j==4)
        for dy,field,c in [(-15,'small',SMALL),(-3,'large',LARGE)]:
            box(274,y+dy,156,8,PALE,3)
            if r[field]:
                box(274,y+dy,156*r[field]/16,8,c,3)
        score(498,y,r)
        text(704,y,f"+{r['gain']} / −{r['loss']}",18,MUTED,False,'middle')
    text(62,644,'Gains and losses compare the same positions, from 2B to 8B.',16,MUTED)
    text(818,210,'When switching is necessary',23,INK,True)
    text(818,242,'Same instruction, opposite first deliveries.',17,MUTED)
    text(818,267,'Both commands and both finishes must be right.',17,MUTED)
    for x,k,c in [(1094,'2B',SMALL),(1199,'8B',LARGE)]:
        text(x,306,k,16,c,True,'middle')
    for i,(k,label) in enumerate(labels[4:]):
        y = 344+i*42
        text(818,y,label,18,INK,i==0)
        score(1094,y,switches[k]['both_correct_and_completed'])
    box(818,455,435,1,EDGE)
    text(818,495,'Did B get the same input?',22,INK,True)
    split = doc['calls']['second_to_basket']['partition']
    need(sum(split.values())==16,'second stage accounting')
    text(818,542,f"{split['same_input']} / 16",33,LARGE,True)
    text(951,541,'identical second questions',18,MUTED)
    text(818,583,f"Different images: {split['different_input']}    ·    Neither asked: {split['neither_asked']}",17)
    text(818,614,f"Only 2B asked: {split['only_small']}    ·    Only 8B asked: {split['only_large']}",17)
    box(38,684,1244,286,'white',15)
    text(62,727,'Control returns and time spent',24,INK,True)
    text(1254,725,'Totals over 16 positions   /   seconds',17,MUTED,False,'end')
    columns = [(240,'On time / issued'),(416,'Not issued'),(552,'Calls'),(695,'Sim'),(829,'Control wall'),
               (985,'Host wait'),(1162,'Worker service')]
    for x,caption in columns:
        text(x,774,caption,17,MUTED,True,'middle')
    for i,(name,c) in enumerate([('small',SMALL),('large',LARGE)]):
        data = doc[name]
        g = data['grants']
        y = 818+i*44
        text(65,y,doc['direction'][i],21,c,True)
        vals = [f"{g['returned_on_tick']} / {g['issued']}",g['unissued_after_invalid'],data['calls']['count']]
        times = [data[k] for k in ('sim_ns','wall_ns','host_wait_ns')]+[data['calls']['service_within_exchange_ns']]
        vals.extend(f'{n/1e9:.2f}' for n in times)
        for (x,_),value in zip(columns,vals,strict=True):
            text(x,y,value,20,c,True,'middle')
    box(62,887,1194,1,EDGE)
    text(62,919,'Worker service includes preprocessing and sits inside host waiting. Do not add the two. Replay and warm-up are separate.',17,MUTED)
    text(62,949,'The simulated clock counts only issued blocks. These are measured waits, not a real-time deployment test.',17,MUTED)
    text(46,1013,'A controlled skill supervisor, not an unrestricted agent or a test of model size in isolation.',18,INK,True)
    text(1270,1013,'Pair record  /  '+pin(doc)[:16],16,MUTED,False,'end')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)+b'\n'


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ('small','large'):
        cli.add_argument('--'+name,required=True,type=Path)
        cli.add_argument('--'+name+'-seal',required=True)
        cli.add_argument('--'+name+'-anchor',required=True)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument('--out',type=Path)
    action.add_argument('--verify',type=Path)
    args = cli.parse_args()
    data = compare(big.read(args.small),big.read(args.large),args.small_seal,args.large_seal,
                   args.small_anchor,args.large_anchor)
    page = svg(data)
    if args.verify:
        need(args.verify.read_bytes().replace(b'\r\n',b'\n')==page,'altered or different card')
    else:
        with args.out.open('xb') as dest:
            dest.write(page)
    print('Paired evidence:',pin(data),'Page:',big.sha(page))


if __name__=='__main__':
    main()
