"""voice.py [voice] [speed]  one WAV per line from the local Kokoro server, silence cut, into vo/NN.wav. Prints lengths."""
import json,sys,urllib.request,io,wave,os,numpy as np
from concurrent.futures import ThreadPoolExecutor
C=json.load(open('script.json',encoding='utf8'));L=[l['say'] for l in C['lines']]
V=sys.argv[1] if len(sys.argv)>1 else C['voice'];S=float(sys.argv[2]) if len(sys.argv)>2 else C['speed'];os.makedirs('vo',exist_ok=True)
def go(a):
    i,t=a;r=urllib.request.Request('http://localhost:7860/v1/audio/speech',json.dumps(dict(model='kokoro',input=t,voice=V,response_format='wav',speed=S)).encode(),{'Content-Type':'application/json'})
    w=wave.open(io.BytesIO(urllib.request.urlopen(r,timeout=90).read()));sr=w.getframerate();x=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768
    if w.getnchannels()==2:x=x.reshape(-1,2).mean(1)
    h=sr//100;e=np.array([np.sqrt((x[k:k+h]**2).mean()) for k in range(0,len(x)-h,h)]);on=np.where(e>.008)[0];out=[];last=0   # keep 30 ms before, 90 ms after; inner pauses at most 160 ms
    keep=np.zeros(len(e),bool)
    for k in on:keep[max(0,k-3):k+9]=True
    gap=0
    for k in range(on[0],on[-1]):
        gap=0 if keep[k] else gap+1
        if 0<gap<=4:keep[k]=True
    x=np.concatenate([x[k*h:k*h+h] for k in range(len(e)) if keep[k]]);f=sr//200;x[:f]*=np.linspace(0,1,f);x[-4*f:]*=np.linspace(1,0,4*f)
    o=wave.open(f'vo/{i:02}.wav','wb');o.setnchannels(1);o.setsampwidth(2);o.setframerate(sr);o.writeframes((x*32767).astype(np.int16).tobytes());return i,len(x)/sr,t
with ThreadPoolExecutor(2) as ex:R=list(ex.map(go,enumerate(L)))
for i,d,t in R:print(f'{i:2} {d:5.2f}  {t}')
print('total',round(sum(r[1] for r in R),2))
