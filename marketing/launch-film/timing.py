"""timing.py [model.onnx]  puts each line of vo/ at its start time, writes vo.wav (48 kHz) and words.js with word starts."""
import os,sys,json,re,wave,numpy as np,onnxruntime as ort,torch,torchaudio.functional as AF
from math import gcd
C=json.load(open('script.json',encoding='utf8'));START=[l['at'] for l in C['lines']];LINES=[l.get('align',l['say']) for l in C['lines']];MODEL=sys.argv[1] if len(sys.argv)>1 else os.path.expanduser('~/.claude/skills/saas-launch-video/model/wav2vec2-base-960h.onnx')
DUR=C['dur'];V={c:i for i,c in enumerate(['<pad>','<s>','</s>','<unk>','|',*"ETAONIHSRDLUMWCFGYPBVK'XJQZ"])}
s=ort.InferenceSession(MODEL,providers=['CPUExecutionProvider']);mix=np.zeros(int(DUR*48000),np.float32);W=[]
for i,(a,t) in enumerate(zip(START,LINES)):
    w=wave.open(f'vo/{i:02}.wav');sr=w.getframerate();x=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768;d=len(x)/sr
    rs=lambda r:np.interp(np.arange(int(d*r))/r,np.arange(len(x))/sr,x).astype(np.float32)
    k=int(a*48000);y=rs(48000);mix[k:k+len(y)]+=y;z=rs(16000);q=np.concatenate([np.zeros(1600,np.float32),z,np.zeros(3200,np.float32)]);D=len(q)/16000
    lp=torch.log_softmax(torch.tensor(s.run(None,{s.get_inputs()[0].name:((q-q.mean())/q.std())[None]})[0]),-1);T=[];own=[]
    for j,u in enumerate(t.split()):
        if j:T.append(4);own.append(-1)
        for c in re.sub(r"[^A-Z']",'',u.upper()):T.append(V[c]);own.append(j)
    al,sc=AF.forced_align(lp,torch.tensor([T]),blank=0);sp=AF.merge_tokens(al[0],sc[0].exp(),blank=0);h=D/lp.shape[1]
    L=[]
    for j,u in enumerate(t.split()):m=[p for p,o in zip(sp,own) if o==j];L.append(round(a+max(0,m[0].start*h-.1),3))
    W.append(dict(a=a,b=round(a+d,3),w=L));print(i,f'{a:.2f}-{a+d:.2f}',' '.join(f'{u}@{v:.2f}' for u,v in zip(t.split(),L)), 'OVERLAP' if i+1<len(START) and a+d>START[i+1] else '')
o=wave.open('vo.wav','wb');o.setnchannels(1);o.setsampwidth(2);o.setframerate(48000);o.writeframes((np.clip(mix,-1,1)*32767).astype(np.int16).tobytes());o.close()
open('words.js','w').write(f'export const DUR={DUR},DROP={C["drop"]},LOGO={C["logo"]},L={json.dumps(W)};\n')
