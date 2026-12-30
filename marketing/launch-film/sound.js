// Score (120 BPM: intro, drop at DROP, last chord at LOGO) and the effect kit, all made with Web Audio.
import {L,DUR,DROP,LOGO} from './words.js';
const SR=48000,B=.5,D0=DROP,hz=m=>440*Math.pow(2,(m-69)/12),w=(l,k)=>L[l].w[k];
const rng=s=>()=>{s=s+0x6D2B79F5|0;let x=Math.imul(s^s>>>15,1|s);x=x+Math.imul(x^x>>>7,61|x)^x;return((x^x>>>14)>>>0)/4294967296};
async function stem(build){const x=new OfflineAudioContext(2,DUR*SR,SR),r=rng(7),nb=x.createBuffer(1,SR*4,SR),d=nb.getChannelData(0);for(let i=0;i<d.length;i++)d[i]=r()*2-1;
 const ir=x.createBuffer(2,SR*1.9,SR);for(const c of[0,1]){const q=ir.getChannelData(c);for(let i=0;i<q.length;i++)q[i]=(r()*2-1)*Math.pow(1-i/q.length,3)*.5}
 const out=x.createGain(),rv=x.createConvolver(),send=x.createGain();rv.buffer=ir;send.connect(rv).connect(out);out.connect(x.destination);
 const node=(pan=0,wet=.2,to=out)=>{const g=x.createGain(),p=x.createStereoPanner(),s=x.createGain();p.pan.value=pan;s.gain.value=wet;g.connect(p);p.connect(to);p.connect(s).connect(send);return g};
 const K={x,out,node,
  noise(a,b,type,f,f2,q,v,{pan=0,wet=.15,peak=.5,to}={}){if(a<0){a=0}const s=x.createBufferSource(),l=x.createBiquadFilter(),g=node(pan,wet,to);s.buffer=nb;s.loop=true;l.type=type;l.Q.value=q;l.frequency.setValueAtTime(f,a);l.frequency.exponentialRampToValueAtTime(f2,b);g.gain.setValueAtTime(.0001,a);g.gain.linearRampToValueAtTime(v,a+(b-a)*peak);g.gain.linearRampToValueAtTime(.0001,b);s.connect(l).connect(g);s.start(a,r()*2);s.stop(b)},
  tone(a,f,len,v,{type='sine',f2,at=.004,pan=0,wet=.15,cut,to}={}){if(a<0||a>DUR-.05)return;const o=x.createOscillator(),g=node(pan,wet,to);o.type=type;o.frequency.setValueAtTime(f,a);if(f2)o.frequency.exponentialRampToValueAtTime(f2,a+len*.8);g.gain.setValueAtTime(.0001,a);g.gain.linearRampToValueAtTime(v,a+at);g.gain.exponentialRampToValueAtTime(.0001,a+len);if(cut){const l=x.createBiquadFilter();l.frequency.setValueAtTime(cut,a);l.frequency.exponentialRampToValueAtTime(Math.max(200,cut*.25),a+len);o.connect(l).connect(g)}else o.connect(g);o.start(a);o.stop(a+len+.02)}};
 build(K);return x.startRendering()}
const CH=[[45,57,60,64,67],[41,57,60,65,67],[48,55,60,64,67],[43,55,59,62,67]];           // Am7 F C G, one per bar
export const music=()=>stem(K=>{const Z=LOGO,{x,out,node}=K,g=out.gain,duck=.5;g.setValueAtTime(1,0);
 // step back under each spoken line
 L.forEach((l,i)=>{const n=L[i+1],p=L[i-1];if(!p||l.a-p.b>.22)g.setTargetAtTime(duck,Math.max(0,l.a-.05),.04);if(!n||n.a-l.b>.22)g.setTargetAtTime(1,l.b,.07)});
 const pump=x.createGain();pump.connect(out);const beats=[];for(let t=D0;t<Z-.05;t+=B)beats.push(t);
 beats.forEach(t=>{pump.gain.setValueAtTime(.38,t);pump.gain.linearRampToValueAtTime(1,t+.3)});
 // opening: low drone, ticking pulse, rise into the drop
 for(const[f,v]of[[55,.16],[82.4,.09],[110,.06]]){const o=x.createOscillator(),q=node(0,.3);o.type='triangle';o.frequency.value=f;q.gain.setValueAtTime(.0001,0);q.gain.linearRampToValueAtTime(v,.8);q.gain.setValueAtTime(v,D0-.35);q.gain.linearRampToValueAtTime(.0001,D0-.03);o.connect(q);o.start(0);o.stop(D0)}
 for(let i=0;.25+i*.25<D0-.3;i++)K.tone(.25+i*.25,hz([69,72,76,79][i%4]),.35,.05+.03*(i/13),{type:'triangle',pan:i%2?.35:-.35,wet:.5,cut:1200+i*250});
 K.noise(Math.max(.1,D0-1.65),D0-.03,'bandpass',300,6500,1.2,.17,{peak:.97,wet:.3});K.tone(Math.max(.1,D0-1.63),110,1.6,.09,{type:'sawtooth',f2:440,at:1.4,cut:900});
 // drums
 beats.forEach((t,i)=>{if(t>Z-.95)return;K.tone(t,150,.26,.62,{f2:44,at:.002,wet:.02});K.noise(t,t+.018,'highpass',2500,2500,.7,.12,{peak:.1,wet:0});if(i%2)for(const o of[0,.012])K.noise(t+o,t+.15+o,'bandpass',1700,1200,.8,.17,{peak:.04,wet:.3});K.noise(t+.25,t+.31,'highpass',8000,8000,.7,.085,{peak:.08,pan:.2,wet:.05});for(const o of[.125,.375])K.noise(t+o,t+o+.03,'highpass',9500,9500,.7,.035,{peak:.1,pan:-.25,wet:0})});
 // bass, chords, arpeggio
 for(let b=0,t=D0;t<Z-.05;b++,t+=2){const c=CH[b%4];for(let i=0;i<8;i++){const a=t+i*.25;if(a>Z-.9)break;if(i%2||i==0)K.tone(a,hz(c[0]-12+(i==7?12:0)),.24,.3,{type:'triangle',cut:700,wet:0,to:pump})}
  c.slice(1).forEach((m,j)=>{for(const dt of[-7,7]){const o=x.createOscillator(),l=x.createBiquadFilter(),q=node(dt/14,.35,pump);o.type='sawtooth';o.frequency.value=hz(m);o.detune.value=dt;l.frequency.setValueAtTime(700+b*130,t);l.frequency.linearRampToValueAtTime(1300+b*170,t+2);const e=Math.min(t+2,Z-.05);q.gain.setValueAtTime(.0001,t);q.gain.linearRampToValueAtTime(.028,t+.03);q.gain.setValueAtTime(.028,e-.08);q.gain.linearRampToValueAtTime(.0001,e);o.connect(l).connect(q);o.start(t);o.stop(e)}});
  for(let i=0;i<16;i++){const a=t+i*.125;if(a>Z-.9)break;K.tone(a,hz(c[1+[0,2,1,3,2,1,3,2][i%8]]+12),.2,.05+(i%4==0?.02:0),{type:'square',pan:i%2?.45:-.45,wet:.4,cut:1500+b*220})}}
 K.noise(Z-.95,Z-.01,'highpass',500,7000,.8,.12,{peak:.96,wet:.3});
 // logo: open C chord, bell line, long tail
 [36,48,55,60,64,67,72].forEach((m,j)=>{K.tone(Z,hz(m),3.1,j<2?.2:.06,{type:j<2?'triangle':'sawtooth',at:.02,cut:j<2?900:2400,pan:(j-3)*.12,wet:.5})});[36,48,55,60,64,67,72].forEach((m,j)=>{for(const dt of[-6,6]){const o=x.createOscillator(),l=x.createBiquadFilter(),q=node((j-3)*.15,.4);o.type=j<2?'triangle':'sawtooth';o.frequency.value=hz(m);o.detune.value=dt;l.frequency.setValueAtTime(3200,Z);l.frequency.linearRampToValueAtTime(1100,DUR-.2);const v=j<2?.11:.04;q.gain.setValueAtTime(.0001,Z);q.gain.linearRampToValueAtTime(v,Z+.05);q.gain.setValueAtTime(v,DUR-1.3);q.gain.linearRampToValueAtTime(.0001,DUR-.05);o.connect(l).connect(q);o.start(Z);o.stop(DUR-.02)}});K.tone(Z,130,.9,.6,{f2:36,wet:.1});K.noise(Z,Z+1.6,'highpass',5000,3000,.5,.09,{peak:.01,wet:.5});
 [[0,72],[.25,76],[.5,79],[.75,84],[1.25,83],[1.5,79],[1.75,84]].forEach(([o,m])=>K.tone(Z+.5+o,hz(m+0),1.1,.07,{pan:o%.5?.3:-.3,wet:.6}));g.setValueAtTime(1,DUR-.5);g.linearRampToValueAtTime(0,DUR)});
// effect kit: whoosh = transition, pop = thing appears, tick = small UI, chime = success, boom = impact, flap = paper
const fx=({noise:N,tone:S})=>{const
 whoosh=(t,v=.2,p=0,d=.42)=>N(t-d*.6,t+d*.4,'bandpass',380,2600,1,v,{peak:.6,pan:p,wet:.25}),pop=(t,f=620,v=.16,p=0)=>{S(t,f,.11,v,{f2:f*1.7,pan:p});N(t,t+.012,'highpass',3000,3000,.7,v*.4,{peak:.1})},
 tick=(t,v=.1,p=0)=>{N(t,t+.02,'bandpass',4200,3000,2,v*1.6,{peak:.08,pan:p,wet:.05});S(t,2100,.03,v*.4,{pan:p})},chime=(t,f,v=.09,p=0)=>{S(t,f,.55,v,{pan:p,wet:.45});S(t,f*2.01,.3,v*.35,{pan:p,wet:.45})},boom=(t,v=.6)=>{S(t,120,.8,v,{f2:32,wet:.1});N(t,t+.3,'lowpass',900,120,.7,v*.55,{peak:.03,wet:.25})},flap=(t,v=.1,p=0)=>{N(t,t+.07,'bandpass',1500,3400,.9,v,{peak:.25,pan:p,wet:.2})};
 return{N,S,whoosh,pop,tick,chime,boom,flap}};
export const effects=cues=>stem(K=>cues(fx(K)));
const wav=b=>{const n=b.length,d=new DataView(new ArrayBuffer(44+n*4)),s=(o,t)=>[...t].forEach((q,i)=>d.setUint8(o+i,q.charCodeAt(0)));s(0,'RIFF');d.setUint32(4,36+n*4,true);s(8,'WAVEfmt ');d.setUint32(16,16,true);d.setUint16(20,1,true);d.setUint16(22,2,true);d.setUint32(24,SR,true);d.setUint32(28,SR*4,true);d.setUint16(32,4,true);d.setUint16(34,16,true);s(36,'data');d.setUint32(40,n*4,true);const m=[0,1].map(k=>b.getChannelData(k));for(let i=0;i<n;i++)for(const k of[0,1])d.setInt16(44+i*4+k*2,Math.max(-1,Math.min(1,m[k][i]*.6))*32767,true);return new Blob([d.buffer])};
const b64=b=>new Promise(r=>{const f=new FileReader;f.onload=()=>r(f.result.split(',')[1]);f.readAsDataURL(b)});export const publish=cues=>{window.stems=async n=>b64(wav(await(n=='music'?music():effects(cues))));window.ready=Promise.resolve(true)};
export {hz,w,rng};
