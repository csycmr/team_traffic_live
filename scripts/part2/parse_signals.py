import re, subprocess, sys, os, json, glob, html
import pandas as pd
SRC=sys.argv[1]; OUT=sys.argv[2]
W=re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>')
rows=[]; meta=[]
for f in sorted(glob.glob(os.path.join(SRC,'*.pdf'))):
    name=os.path.basename(f)
    h=subprocess.run(['pdftotext','-bbox','-f','1','-l','1',f,'-'],capture_output=True,text=True).stdout
    words=[(float(a),float(b),float(c),float(d),html.unescape(w)) for a,b,c,d,w in W.findall(h)]
    txt=subprocess.run(['pdftotext','-layout','-f','1','-l','1',f,'-'],capture_output=True,text=True).stdout
    m=re.search(r'교차로번호:\s*(\d+)',txt); itst=m.group(1) if m else re.match(r'(\d+)',name).group(1)
    m=re.search(r'교차로명:\s*(\S+)',txt); nm=m.group(1) if m else ''
    m=re.search(r'시행일:\s*([\d.]+)',txt); eff=m.group(1).strip('.') if m else ''
    heads={}
    for x0,y0,x1,y1,w in words:
        mm=re.fullmatch(r'([1-8])현시',w)
        if mm and y0<120 and int(mm.group(1)) not in heads: heads[int(mm.group(1))]=((x0+x1)/2,y0)
    jy=[y0 for x0,y0,x1,y1,w in words if w.startswith('주현시')]
    if not heads or not jy:
        meta.append(dict(file=name,itst=itst,name=nm,eff=eff,status='no_header')); continue
    hy=min(v[1] for v in heads.values()); jtop=min(jy)
    xs=sorted((v[0],k) for k,v in heads.items())
    def col(x):
        return min(xs,key=lambda t:abs(t[0]-x))[1]
    dist={}
    for x0,y0,x1,y1,w in words:
        if hy+5<y0<jtop-3 and x0>190:
            for d in re.findall(r'(\d+(?:\.\d+)?)m',w):
                d=float(d)
                if 3<=d<=80: dist.setdefault(col((x0+x1)/2 if len(w)<8 else x0+10),[]).append(d)
    # ped header blocks
    gh=[(x0,x1,y0) for x0,y0,x1,y1,w in words if w=='보행녹색']
    fh=[(x0,x1,y0) for x0,y0,x1,y1,w in words if w=='보행점멸']
    blocks=[]
    for (gx0,gx1,gy) in gh:
        fx=[t for t in fh if abs(t[2]-gy)<4]
        if not fx: continue
        fx0,fx1,_=fx[0]
        def vals(xa,xb):
            out=[]
            for x0,y0,x1,y1,w in words:
                if gy+8<y0<gy+40 and x0>=xa-15 and x1<=xb+40 and re.fullmatch(r'\d+(:\d+)+',w): out.append((y0,[int(v) for v in w.split(':')]))
            return [v for _,v in sorted(out)]
        G=vals(gx0,gx1); Fl=vals(fx0,fx1)
        # label of block (일반/보행시차)
        lab=[w for x0,y0,x1,y1,w in words if x0<60 and abs(y0-gy)<12 and ('주현시' in w or '(' in w)]
        blocks.append(dict(y=gy,G=G,F=Fl,label=' '.join(lab)))
    note=txt[txt.find('참고'):] if '참고' in txt else ''
    note=re.sub(r'\s+',' ',note)[:400]
    meta.append(dict(file=name,itst=itst,name=nm,eff=eff,status='ok',nblocks=len(blocks),dist=json.dumps(dist),note=note))
    for bi,b in enumerate(blocks):
        nring=min(len(b['G']),len(b['F']))
        for p in range(1,9):
            Ts=[]
            for r in range(nring):
                g=b['G'][r]; fl=b['F'][r]
                if p-1<len(g) and p-1<len(fl) and g[p-1]+fl[p-1]>0: Ts.append((g[p-1],fl[p-1]))
            if not Ts: continue
            L=max(dist.get(p,[0]))
            gmax,fmax=max(Ts,key=lambda t:t[0]+t[1])
            rows.append(dict(file=name,itst=itst,name=nm,eff=eff,block=bi,block_label=b['label'],phase=p,L=L if L>0 else None,
                             green=gmax,flash=fmax,T=gmax+fmax,nring_with_ped=len(Ts),
                             Tmin=min(a+c for a,c in Ts)))
pd.DataFrame(meta).to_csv(OUT+'_meta.csv',index=False)
pd.DataFrame(rows).to_csv(OUT+'_phase.csv',index=False)
print(len(meta),len(rows))
