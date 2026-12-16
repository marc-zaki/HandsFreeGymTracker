import sys, io, contextlib, random, json, math, time, tempfile, statistics as st
sys.path.insert(0,'engine'); import stubs
from pathlib import Path
buf=io.StringIO()
with contextlib.redirect_stdout(buf):
    import types
    # import selftest helpers without running its checks: exec up to the first print
    src=open('engine/selftest.py').read().split('print("== each exercise')[0]
    g={'__name__':'st'}; exec(src,g)
pose=g['pose']; P=g['P']; frames=g['frames']; play=g['play']; EX=g['EXERCISE']
R=random.Random(484)
def noisy(fr, s_img, s_w):
    out=[]
    for lm,wl in fr:
        out.append(([P(p.x+R.gauss(0,s_img),p.y+R.gauss(0,s_img),p.z,p.visibility) for p in lm],
                    [P(p.x+R.gauss(0,s_w),p.y+R.gauss(0,s_w),p.z+R.gauss(0,s_w)) for p in wl]))
    return out
res={}
# A: rep counting vs noise and tempo
NOISE=[(0,0),(0.005,0.01),(0.01,0.02),(0.02,0.04),(0.03,0.06)]
TEMPO=[12,18,30]  # frames per rep at 12 fps -> 1.0, 1.5, 2.5 s
A=[]
with contextlib.redirect_stdout(io.StringIO()):
  for ex,mk in EX.items():
    for ni,(si,sw) in enumerate(NOISE):
      for tp in TEMPO:
        true=cnt=fp=0
        for trial in range(5):
            peak=R.uniform(0.9,1.0)
            fr=noisy(frames(mk,10,peak=peak,per_rep=tp),si,sw)
            c,_,_=play(fr,ex); true+=10; cnt+=c[ex]; fp+=sum(v for k,v in c.items() if k!=ex)
        A.append(dict(ex=ex,img=si,world=sw,tempo=tp,true=true,counted=cnt,other=fp))
res['A']=A
# A2: idle false positives under noise (standing still 60 s)
A2=[]
with contextlib.redirect_stdout(io.StringIO()):
  for si,sw in NOISE:
    c,_,_=play(noisy([g['standing']()]*720,si,sw),'curl'); A2.append(dict(img=si,world=sw,reps=sum(c.values())))
res['A2']=A2
# A3: faults: depth + kneesOut detection rate
A3=[]
with contextlib.redirect_stdout(io.StringIO()):
  for si,sw in NOISE:
    sh=play(noisy(frames(EX['squat'],10,peak=0.6),si,sw),'squat')[1].count('depth')
    kn=play(noisy(frames(lambda s:g['standing'](squat=s,knee_in=True),10),si,sw),'squat')[1].count('kneesOut')
    clean=play(noisy(frames(EX['squat'],10),si,sw),'squat')[1]
    A3.append(dict(img=si,world=sw,depth=sh,knees=kn,false=len(clean)))
res['A3']=A3
# B: DollarPy confusion vs templates per class and noise
B=[]
for k in (1,3,5):
  for si,sw in [(0,0),(0.01,0.02),(0.02,0.04)]:
    with contextlib.redirect_stdout(io.StringIO()):
      pose.TEMPLATES=Path(tempfile.mkdtemp()); moves=pose.Moves()
      for ex,mk in EX.items():
        for i in range(k):
          play(frames(mk,1,peak=R.uniform(0.9,1.0),per_rep=18),ex,moves,record=True)
      conf={a:{b:0 for b in list(EX)+['none']} for a in EX}
      for ex,mk in EX.items():
        for trial in range(4):
          tp=R.choice(TEMPO)
          _,_,v=play(noisy(frames(mk,5,peak=R.uniform(0.85,1.0),per_rep=tp),si,sw),ex,moves)
          for x in v: conf[ex][x or 'none']+=1
    B.append(dict(k=k,img=si,world=sw,conf=conf))
res['B']=B
# D: gesture hold timing
D=[]
for jitter in (0.0,0.005,0.01,0.02,0.04):
  fired=lat=0; lats=[]
  for trial in range(50):
    G=pose.Gestures(); t=0; got=None
    for f in range(36):  # 3 s at 12 fps
      t=f/12; e=G.update('Thumb_Up',(0.5+R.gauss(0,jitter),0.5+R.gauss(0,jitter)),t)
      if e and got is None: got=t
    if got is not None: fired+=1; lats.append(got)
  D.append(dict(jitter=jitter,fired=fired,trials=50,median_s=st.median(lats) if lats else None))
# moving hand with thumbs-up label: must never fire
mv=0
for trial in range(50):
  G=pose.Gestures()
  for f in range(36):
    t=f/12; x=0.3+0.4*f/36
    if G.update('Thumb_Up',(x,0.5),t): mv+=1
res['D']=D; res['D_moving']=dict(trials=50,fired=mv)
json.dump(res,open('results.json','w'),indent=1)
print(json.dumps(res['A2']),json.dumps(res['A3']),json.dumps(res['D']),res['D_moving'])
