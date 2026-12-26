"""Trains the aligner on Phonon 13M and 31M with six voices held out, the sound bent in many ways: pitch and vocal tract, speed, tone, band, noise, room.
train_wide.py 24 wide.pt   writes wide.npz too, which is ltk/assets/align_wide.npz"""
import sys,glob,pickle,time,math,os; W="."; L=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..")
import numpy as np, torch, torch.nn as nn, torch.nn.functional as F
import train as T0
from feats import quiet
import importlib.util
sp=importlib.util.spec_from_file_location("al_",L+"/ltk/align.py"); A=importlib.util.module_from_spec(sp); sp.loader.exec_module(A)
torch.set_num_threads(3); torch.manual_seed(1); rng=np.random.default_rng(1); OUT=set("Zoey Hugh Hadley Edwin Juniper Teddy".split())
hz=700*(10**(np.linspace(*2595*np.log10(1+np.array([80,10000])/700),42)/2595)-1); C=hz[1:-1]
def old():
    fs=[f for f in sorted(glob.glob(W+"/train/*.pkl")) if pickle.load(open(f,"rb"))[0]["voice"] not in OUT]; print(len(fs),"files of 13M")
    return [(x.astype(np.float16),y,lo,hi,quiet(x.astype(np.float32)),np.array([T0.CH[i-1].isalpha() for i in y])) for x,y,lo,hi,q in T0.load(fs)]
def new():
    out=[]
    for f in sorted(glob.glob("tr31/*.pkl")):
        for o in pickle.load(open(f,"rb")):
            sy=o["sy"]; N=len(o["x"]); at={i:(a,b) for i,a,b in o["at"]}; lo=np.full(len(sy),-1); hi=np.full(len(sy),-1)
            for k,i in enumerate(o["own"]):
                if i>=0 and i in at: lo[k],hi[k]=at[i][0]-12,at[i][1]+12
            for k in range(len(sy)):
                if lo[k]<0:
                    p=[j for j in range(k-1,-1,-1) if hi[j]>=0 and sy[j].isalpha()][:1]; n=[j for j in range(k+1,len(sy)) if sy[j].isalpha() and lo[j]>=0][:1]
                    lo[k]=lo[p[0]]+8 if p else 0; hi[k]=hi[n[0]] if n else N+9
            lo[0]=0; hi[-1]=N+9
            out.append((o["x"],np.array([A.SYMBOLS.index(c)+1 for c in sy]),np.maximum(0,lo),hi,quiet(o["x"].astype(np.float32)),np.array([c.isalpha() for c in sy])))
    return out
def bend(x):
    """x: log-mel/3, rows of 10 ms. Returns the bent spectrum and the factor of time."""
    x=x.astype(np.float32); n=len(x); r=1.0
    if rng.random()<.6:                                   # vocal tract (and with it the pitch)
        k=rng.uniform(.82,1.22); src=np.interp(C/k,C,np.arange(40)); i=np.clip(np.floor(src).astype(int),0,38); w=(src-i).astype(np.float32); x=x[:,i]*(1-w)+x[:,i+1]*w
    if rng.random()<.6:                                   # speed
        r=rng.uniform(.75,1.3); m=max(20,round(n*r)); t=np.linspace(0,n-1,m); i=np.minimum(t.astype(int),n-2); w=(t-i)[:,None].astype(np.float32); x=x[i]*(1-w)+x[i+1]*w; r=m/n
    top=np.percentile(x.max(1),95); u=np.linspace(-1,1,40)
    e=rng.normal(0,.35)*u+rng.normal(0,.25)*np.cos(np.pi*u)+rng.normal(0,.2)*np.cos(2*np.pi*u+rng.uniform(0,6))+rng.normal(0,.15)*np.cos(4*np.pi*u+rng.uniform(0,6)); x=x+e.astype(np.float32)
    if rng.random()<.25: x=np.repeat(x.mean(1,keepdims=True),40,1)*.25+x*.75      # buzzier, flatter formants
    if rng.random()<.25:                                  # a room
        d=rng.uniform(.03,.1); y=x.copy()
        for t in range(1,len(y)): y[t]=np.maximum(y[t],y[t-1]-d)
        x=np.logaddexp(3*x,3*(y-rng.uniform(.5,1.6)))/3
    if rng.random()<.5:                                   # noise
        f=top-rng.uniform(2.2,4.7)+rng.normal(0,.3)*u+rng.normal(0,.06,x.shape); x=np.logaddexp(3*x,3*f)/3
    if rng.random()<.2: b=rng.integers(24,38); x[:,b:]=x[:,b:].min()               # a phone's band
    x=np.maximum(x,np.percentile(x.max(1),95)-14/3)
    if rng.random()<.3:                                   # frames lost, bands lost
        a=rng.integers(0,40); x[:,a:a+rng.integers(1,5)]=x.mean()
    x=(x-x.mean(0))*rng.uniform(.85,1.15); return x.astype(np.float32)+rng.normal(0,.05,x.shape).astype(np.float32),r
NEG,NTOT=600,3000
def run(net,D,b,guide,aug=True):
    X=[bend(D[i][0]) if aug else (D[i][0].astype(np.float32),1.0) for i in b]; T=max(len(x) for x,_ in X); N=max(len(D[i][1]) for i in b)
    x=np.zeros((len(b),40,T),np.float32); y=np.zeros((len(b),N),np.int64); m=np.full((len(b),T,N),-1e4,np.float32); tt=np.arange(T)[:,None]
    for r,i in enumerate(b):
        d=D[i]; z,k=X[r]; n=len(d[1]); x[r,:,:len(z)]=z.T; y[r,:n]=d[1]
        m[r,:,:n]=np.where((tt>=d[2]*k-1)&(tt<d[3]*k+1),0,-1e4) if guide else 0
        q=d[4]; q=q[np.minimum((np.arange(len(z))/k).astype(int),len(q)-1)]; m[r,:len(z),:n]+=-3.*(q[:,None]&d[5][None])
    x=torch.from_numpy(x); y=torch.from_numpy(y); a=net.audio(x); k,bb=net.text(y); s=torch.einsum("bdt,bdn->btn",a,k)/8+bb[:,None]
    K=k.transpose(1,2)[y>0]; B=bb[y>0]; q=torch.randperm(len(K))[:NEG]; neg=torch.einsum("bdt,md->btm",a,K[q])/8+B[q]
    own=s.masked_fill((y==0)[:,None],-1e4); Z=torch.logaddexp(torch.logsumexp(own,-1),torch.logsumexp(neg,-1)+math.log(NTOT/len(q)))
    lp=(own+torch.from_numpy(m)-Z[...,None]).transpose(0,1); Tn=torch.tensor([len(z) for z,_ in X])
    return F.ctc_loss(F.pad(lp,(1,0),value=-1e3),torch.arange(1,N+1)[None].expand(len(b),N),Tn,torch.tensor([len(D[i][1]) for i in b]),reduction="none",zero_infinity=True),Tn
if __name__=="__main__":
    D=old()+new(); rng.shuffle(np.arange(3)); ix=rng.permutation(len(D)); va=[D[i] for i in ix[:120]]; D=[D[i] for i in ix[120:]]
    h=int(sys.argv[3]) if len(sys.argv)>3 else 112; net=T0.Net(h=h); print(len(D),"utterances",round(sum(len(d[0]) for d in D)/360000,2),"h;",sum(p.numel() for p in net.parameters()),"numbers",flush=True)
    if len(sys.argv)>4: net.load_state_dict(torch.load(sys.argv[4]))
    E=int(sys.argv[1]); T0.rng=rng; nb=len(T0.batches(D)); opt=torch.optim.AdamW(net.parameters(),2e-3,weight_decay=1e-3); sch=torch.optim.lr_scheduler.OneCycleLR(opt,3e-3,total_steps=E*nb+80,pct_start=.15); t0=time.time()
    for e in range(E):
        net.train(); tot=[]
        for b in T0.batches(D):
            l,n=run(net,D,b,e<E*.6); l=l.sum()/n.sum(); opt.zero_grad(); l.backward(); nn.utils.clip_grad_norm_(net.parameters(),1.); opt.step(); sch.step(); tot.append(l.item())
        net.eval()
        with torch.no_grad(): v=np.mean([float((lambda l,n:l[0]/n[0])(*run(net,va,[i],False,False))) for i in range(len(va))])
        print(e,"train",round(np.mean(tot),3),"val",round(float(v),3),"s",round(time.time()-t0),flush=True); torch.save(net.state_dict(),sys.argv[2])
        d=net.state_dict(); np.savez(sys.argv[2][:-3]+".npz",**{k:v.numpy().astype(np.float16) for k,v in d.items()})
