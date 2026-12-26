"""Speech for align_wide.npz from Phonon 31M: 24 voices (six held out). Keeps the spectrum, and a guide from the aligner made for Phonon 13M."""
import sys,os,json,glob,re,random,pickle,time,ast,warnings; warnings.simplefilter("ignore")
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),"..",".."))
from ltk import voice as V, align as A; import numpy as np
from ltk.voices.phonon import WHO
OUT="Zoey Hugh Hadley Edwin Juniper Teddy".split()
VS=[n for k in WHO if k!="characters" for n in WHO[k].split(", ") if n not in OUT]
S=[s for s in json.load(open("sents.json")) if len(s)<230]          # the sentences and phrases of the test were left out here
SP=os.path.dirname(os.path.dirname(np.__file__))+"/"; doc=set()
for pkg in ("scipy/stats","scipy/signal","scipy/optimize","scipy/spatial","sympy/geometry","sympy/physics","sympy/stats","sympy/combinatorics","numpy/random","numpy/linalg","huggingface_hub","sympy/core","scipy/interpolate","scipy/ndimage"):
    for f in glob.glob(SP+pkg+"/**/*.py",recursive=True):
        try: t=ast.parse(open(f).read())
        except Exception: continue
        for n in ast.walk(t):
            if isinstance(n,(ast.FunctionDef,ast.ClassDef,ast.Module)):
                d=ast.get_docstring(n) or ""
                for s in re.split(r"(?<=[.])\s+",re.sub(r"\s+"," ",d)):
                    if re.fullmatch(r"[A-Z][a-z]+( [A-Za-z][a-z']*,?){6,24}\.",s): doc.add(s)
doc=sorted(doc); r=random.Random(77); r.shuffle(doc); r.shuffle(S); print(len(S),"narration",len(doc),"docstring sentences",len(VS),"voices",flush=True)
clean=lambda s: V._script(V._tokens(s))[0]
todo=S+[clean(s) for s in doc[:max(0,2600-len(S))]]; r.shuffle(todo); os.makedirs("tr31",exist_ok=True)
for b in range(0,len(todo),100):
    fn=f"tr31/{b:05d}.pkl"
    if os.path.exists(fn): continue
    v=VS[(b//100)%len(VS)]; e=V.voices.get("phonon-31m/"+v); out=[]; t=time.time()
    for j,s in enumerate(todo[b:b+100]):
        w,_=e.speak(s,1+j%3)
        try: x=A._features(w); sy,own=A._symbols(s); l,d=A.align(w,s)
        except Exception: continue
        if d>7: continue
        out.append(dict(voice=v,text=s,x=x.astype(np.float16),sy="".join(sy),at=[(i,round(a*100),round(b_*100)) for i,a,b_ in l],own=own,doubt=d))
    e.close(); pickle.dump(out,open(fn,"wb")); print(b,v,len(out),"kept",round(sum(len(o["x"]) for o in out)/6000,1),"min in",round(time.time()-t),"s",flush=True)
