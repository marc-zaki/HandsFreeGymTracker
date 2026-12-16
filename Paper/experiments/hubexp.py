import sys,threading,socket,json,time,base64,os,statistics as st
sys.path.insert(0,'engine'); import io,contextlib
import hub
hub.print=lambda *a,**k:None
threading.Thread(target=hub.main,daemon=True).start()
time.sleep(0.5)
def conn(role):
    s=socket.create_connection(("127.0.0.1",9000)); s.sendall((json.dumps({"kind":"hello","role":role})+"\n").encode()); return s
bridge=conn("bridge"); pose=conn("pose"); time.sleep(0.3)
def reader(s,out,n):
    buf=b""
    while len(out)<n:
        buf+=s.recv(1<<20)
        while b"\n" in buf:
            line,buf=buf.split(b"\n",1); m=json.loads(line); out.append((time.perf_counter(),m))
res={}
# events pose->bridge
N=2000; got=[]; th=threading.Thread(target=reader,args=(bridge,got,N)); th.start()
sent={}
for i in range(N):
    sent[i]=time.perf_counter(); pose.sendall((json.dumps({"kind":"event","event":{"type":"hand","i":i,"x":0.5,"y":0.5}})+"\n").encode()); time.sleep(0.002)
th.join()
lat=[(t-sent[m["event"]["i"]])*1000 for t,m in got]
res["event"]=dict(n=N,received=len(got),median_ms=st.median(lat),p95_ms=sorted(lat)[int(.95*N)],max_ms=max(lat))
# frames bridge->pose, ~30KB jpg-size payload
for size,pace in ((15000,0),(30000,0),(30000,1/12)):
  N=500 if not pace else 240; got=[]; th=threading.Thread(target=reader,args=(pose,got,N)); th.start()
  payload=base64.b64encode(os.urandom(size)).decode(); sent={}
  t0=time.perf_counter()
  for i in range(N):
    sent[i]=time.perf_counter(); bridge.sendall((json.dumps({"kind":"frame","i":i,"jpg":payload})+"\n").encode()); time.sleep(pace)
  th.join(); dt=time.perf_counter()-t0
  lat=[(t-sent[m["i"]])*1000 for t,m in got]
  res[f"frame{size}_{'paced' if pace else 'burst'}"]=dict(n=N,received=len(got),fps=N/dt,median_ms=st.median(lat),p95_ms=sorted(lat)[int(.95*N)])
print(json.dumps(res,indent=1)); json.dump(res,open('hub.json','w'))
os._exit(0)
