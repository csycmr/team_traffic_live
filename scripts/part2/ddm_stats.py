import pandas as pd, numpy as np
p=pd.read_csv('sig_phase.csv')
print('pdf',p.file.nunique(),'itst',p.itst.nunique())
b=p[(p.block==0)&p.L.notna()&(p.green>=4)&(p.flash>=4)].copy()
b['v']=b.L/b.flash-0.3
b=b[(b.v>=0.55)&(b.v<=1.1)].copy()
print('valid crosswalk-phase rows',len(b),'intersections',b.itst.nunique())
b['cls']=np.where(b.v<0.85,'느린기준(0.7~0.8)','일반기준(0.9~1.0)')
print(b.cls.value_counts())
b['Lbin']=pd.cut(b.L,[0,20,30,80],labels=['20m이하','20~30m','30m초과'])
print(pd.crosstab(b.Lbin,b.cls,margins=True))
for v in [1.17,0.88,0.78]:
    b[f'w{v}']=b['T']-b.L/v
print(b.groupby('cls')[['w1.17','w0.88','w0.78','green','flash','T','L']].median())
b['flashpace']=b.L/b.flash
print(b.groupby('cls').flashpace.median())
# share where steady green longer than safe-start window for avg elderly
b['strand117']=b.green>b['w1.17']
b['strand088']=b.green>b['w0.88']
print(b.groupby('cls')[['strand117','strand088']].mean())
print(b.groupby(['Lbin','cls'])[['strand117','strand088']].mean().unstack())
print('neg w0.88',(b['w0.88']<0).groupby(b.cls).sum(),'neg w0.78',(b['w0.78']<0).groupby(b.cls).sum())
b.to_csv('ddm_crosswalk_phase_clean.csv',index=False)
# filenames reasons
import re
m=pd.read_csv('sig_meta.csv')
print(m.file.str.extract(r'\(([^)]*)\)')[0].value_counts().head(40))
