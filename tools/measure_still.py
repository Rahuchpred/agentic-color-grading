import sys, numpy as np, colorsys
from PIL import Image
def st(p):
    a=np.asarray(Image.open(p).convert('RGB').resize((480,270)),dtype=float)/255
    y=a@[0.2126,0.7152,0.0722]
    mx=a.max(-1); mn=a.min(-1); s=(mx-mn)/np.maximum(mx,1e-6)
    r,g,b=a[...,0],a[...,1],a[...,2]
    d=np.maximum(mx-mn,1e-6)
    h=np.where(mx==r,((g-b)/d)%6,np.where(mx==g,(b-r)/d+2,(r-g)/d+4))*60
    land=(h>20)&(h<160)&(s>0.12)
    water=(h>170)&(h<250)&(s>0.12)
    f=lambda m,x: float(x[m].mean()) if m.sum()>50 else float('nan')
    return dict(med=np.median(y),p90=np.percentile(y,90),p10=np.percentile(y,10),
      rgb=a.reshape(-1,3).mean(0).round(3).tolist(),
      landfrac=land.mean(),landhue=f(land,h),landsat=f(land,s),landY=f(land,y),
      waterfrac=water.mean(),waterhue=f(water,h),watersat=f(water,s),waterY=f(water,y),con=y.std()/y.mean())
for p in sys.argv[1:]:
    d=st(p); print(p.split('/')[-1][:28].ljust(28),' '.join(f"{k}={v:.3f}" if isinstance(v,float) else f"{k}={v}" for k,v in d.items()))
