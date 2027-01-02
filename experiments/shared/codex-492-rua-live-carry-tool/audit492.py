"""Set-based check of dose pairs and the direction of each correction."""

def recount(rows,result):
    def require(ok):
        if not ok:
            raise ValueError('alternate recount failed')
    cases = {(r['index'],r['role'],r['lost']):r for r in rows}
    require(len(cases) == len(rows) == result['n'])
    universe = set(cases)
    positive = {k for k,v in cases.items() if v['positive']}
    edits = {'continue':set(),'patch':universe,'eef':{k for k,v in cases.items() if v['hand_um']<65000}}
    for kind in ('live','shadow'):
        yes = {k for k,v in cases.items() if v['answer'][kind]}
        edits[kind] = yes ^ positive
        require(len(yes) == result['modes'][kind]['true'])
    for m,e in edits.items():
        require(e=={k for k,v in cases.items() if v['choices'][m]})
        require(result['modes'][m]['patches']==len(e))
    for g in ('strict','tolerant','nominal20','final20'):
        orig,alt = [{k for k,v in cases.items() if v['paths'][i][g]} for i in (0,1)]
        passed = {m:(orig-e)|(alt&e) for m,e in edits.items()}
        for mode,h in passed.items():
            r = result['modes'][mode][g]
            light,heavy = [{k[:2] for k in h if k[2]==u} for u in (2,9)]
            checks = dict(no=orig,yes=alt,chosen=h,possible=orig|alt,informative=orig^alt,rescue=h-orig,
                          harm=orig-h,both=orig&alt,neither=universe-(orig|alt),rescuable=alt-orig,
                          vulnerable=orig-alt,requests_both=light&heavy)
            require(all(r[x]==len(s) for x,s in checks.items()) and r['by_loss']==[len(light),len(heavy)])
        if g=='strict':
            for key,mode in [('add_tool','shadow'),('versus_rule','eef')]:
                before,after = passed[mode],passed['live']
                require(result['selectors'][key] == dict(changed=len(edits[mode]^edits['live']),
                    better=len(after-before),worse=len(before-after),same=len(universe-(before^after))))
    left = {k for k,v in cases.items() if v['ns']['handback']<=350_000_000}
    require(result['clocks']['handback_writable']==len(left) and result['pace_success'] is None and
            result['clocks']['requested_after_expiry']==len(edits['live']-left))
