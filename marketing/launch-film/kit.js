// Kit for code-built launch films: three.js world, drawn UI cards, kinetic type, transitions, motion blur.
import * as T from 'three';
import {RoomEnvironment} from './lib/RoomEnvironment.js';
import {RoundedBoxGeometry} from './lib/RoundedBoxGeometry.js';
import {L,DUR} from './words.js';
export {T,RoundedBoxGeometry,L,DUR};
export const W=1920,H=1080;
export const INK='#070d18',NAVY='#12233A',STEEL='#1B4F86',ACCENT='#FF8B3D',PAPER='#F3F1EA',GREEN='#1F8A63',CORAL='#E5484D',TEAL='#0E6B66',WHITE='#FFFFFF',MUTE='#64788F',BALL_COLOR='#FF8B3D',BALL_GLOW='#FF5A00',CYAN='#4CC4FF'; // Dagsmith's own colours
export const w=(l,k)=>L[l].w[k];
/* ---------- time ---------- */
export const cl=(v,a=0,b=1)=>v<a?a:v>b?b:v,mix=(a,b,u)=>a+(b-a)*u,io=u=>u<.5?4*u*u*u:1-Math.pow(-2*u+2,3)/2;
export const ex=(t,a,d=.5)=>{const u=cl((t-a)/d);return u>=1?1:1-Math.pow(2,-10*u)*(1-u)},ez=(t,a,b)=>io(cl((t-a)/(b-a))),inn=(t,a,b)=>Math.pow(cl((t-a)/(b-a)),3);
export const sp=(t,a,f=13,z=.62)=>{const s=t-a;if(s<=0)return 0;const d=f*Math.sqrt(1-z*z);return 1-Math.exp(-z*f*s)*(Math.cos(d*s)+z*f/d*Math.sin(d*s))};
export const rng=s=>()=>{s=s+0x6D2B79F5|0;let x=Math.imul(s^s>>>15,1|s);x=x+Math.imul(x^x>>>7,61|x)^x;return((x^x>>>14)>>>0)/4294967296};
export const V=(x,y,z)=>new T.Vector3(x,y,z),mk=(a,b)=>{const c=document.createElement('canvas');c.width=a;c.height=b;return c};
/* ---------- renderer ---------- */
export const R=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true,powerPreference:'high-performance'});R.setSize(W,H,false);R.shadowMap.enabled=true;R.shadowMap.type=T.PCFShadowMap;
export const ENV=new T.PMREMGenerator(R).fromScene(new RoomEnvironment(),.04).texture;
export const img=src=>{const i=new Image;i.src=src;return i.decode().then(()=>i)};
export const tex=(c,s=true)=>{const x=c instanceof HTMLImageElement?new T.Texture(c):new T.CanvasTexture(c);x.needsUpdate=true;if(s)x.colorSpace=T.SRGBColorSpace;x.anisotropy=16;return x};
/* ---------- 2D type ---------- */
export const font=(g,z,q=800)=>{g.font=`${q} ${z}px Inter`;g.letterSpacing=(-z*(z>70?.045:.02))+'px'};
export const txt=(g,s,x,y,z,c,q=800,a='left')=>{font(g,z,q);g.textAlign=a;g.textBaseline='alphabetic';g.fillStyle=c;g.fillText(s,x,y)};
export const rr=(g,x,y,a,b,r,c)=>{g.fillStyle=c;g.beginPath();g.roundRect(x,y,a,b,r);g.fill()};
// kinetic headline: lines of words, each word lands on its spoken time
export function head(g,t,lines,times,x,y,z,c,{out=1e9,lh=1.02,center=false,hot={}}={}){let k=0;const o=inn(t,out,out+.22);if(o>=1)return;font(g,z);g.textBaseline='alphabetic';g.textAlign='left';const sw=g.measureText(' ').width;
 lines.forEach((l,i)=>{const ws=l.map(q=>g.measureText(q).width),tw=ws.reduce((a,b)=>a+b,0)+sw*(l.length-1);let X=center?x-tw/2:x;l.forEach((q,j)=>{const u=ex(t,times[k]-.1,.42);if(u>0){g.save();g.globalAlpha*=cl(u*1.6)*(1-o);const b=(1-u)*16+o*14;if(b>.6)g.filter=`blur(${b.toFixed(1)}px)`;g.fillStyle=hot[k]||c;g.fillText(q,X,y+i*z*lh+(1-u)*z*.62-o*z*.5);g.restore()}X+=ws[j]+sw;k++})})}
export const check=(g,x,y,s,u,c=GREEN)=>{if(u<=0)return;g.save();g.translate(x,y);g.scale(u,u);g.fillStyle=c;g.beginPath();g.arc(0,0,s,0,7);g.fill();g.strokeStyle='#fff';g.lineWidth=s*.24;g.lineCap=g.lineJoin='round';g.beginPath();g.moveTo(-s*.42,s*.03);g.lineTo(-s*.1,s*.36);g.lineTo(s*.46,-s*.32);g.stroke();g.restore()};
/* ---------- 3D kit ---------- */
export const SHD=(()=>{const c=mk(256,256),g=c.getContext('2d');g.filter='blur(22px)';g.fillStyle='#000';g.beginPath();g.roundRect(54,54,148,148,16);g.fill();return tex(c)})();
export const GLOW=(()=>{const c=mk(256,256),g=c.getContext('2d'),d=g.createRadialGradient(128,128,0,128,128,128);d.addColorStop(0,'rgba(255,255,255,1)');d.addColorStop(.25,'rgba(255,255,255,.45)');d.addColorStop(.6,'rgba(255,255,255,.09)');d.addColorStop(1,'rgba(255,255,255,0)');g.fillStyle=d;g.fillRect(0,0,256,256);return tex(c)})();
export const glow=(c,s,o=1)=>{const m=new T.Sprite(new T.SpriteMaterial({map:GLOW,color:c,transparent:true,opacity:o,blending:T.AdditiveBlending,depthWrite:false}));m.scale.setScalar(s);return m};
export const BALL=new T.SphereGeometry(1,64,48),BM=new T.MeshPhysicalMaterial({color:BALL_COLOR,roughness:.22,clearcoat:1,clearcoatRoughness:.12,envMapIntensity:.9,emissive:BALL_GLOW,emissiveIntensity:.28});
export function world(bg,{floor=0,key=2.5,env=.55,pos=[-5,9,7],size=9}={}){const s=new T.Scene;s.background=new T.Color(bg);s.environment=ENV;s.environmentIntensity=env;const k=new T.DirectionalLight('#fff6ea',key);k.position.set(...pos);k.castShadow=true;k.shadow.mapSize.set(2048,2048);k.shadow.radius=7;k.shadow.blurSamples=16;k.shadow.bias=-.0006;k.shadow.normalBias=.02;Object.assign(k.shadow.camera,{left:-size,right:size,top:size,bottom:-size,near:.5,far:40});s.add(k,k.target);
 if(floor){const f=new T.Mesh(new T.PlaneGeometry(200,200),new T.ShadowMaterial({opacity:floor}));f.rotation.x=-Math.PI/2;f.receiveShadow=true;s.add(f)}
 const ball=new T.Mesh(BALL,BM);ball.castShadow=true;s.add(ball);const cam=new T.PerspectiveCamera(30,W/H,.1,200);return{s,cam,ball,key:k}}
export const look=(c,p,q,roll=0)=>{c.position.copy(p);c.up.set(Math.sin(roll),Math.cos(roll),0);c.lookAt(q);c.updateMatrixWorld()};
export const px=(c,x,y,d)=>{const v=V(x/W*2-1,1-y/H*2,.5).unproject(c).sub(c.position).normalize(),f=V(0,0,-1).applyQuaternion(c.quaternion);return c.position.clone().addScaledVector(v,d/v.dot(f))}; // screen pixel at depth d
export const setB=(o,p,r,sq=0)=>{o.ball.position.copy(p);o.ball.scale.set(r*(1+sq*.35),r*(1-sq*.45),r*(1+sq*.35));o.ball.visible=r>.001};
export const PW=1.7,PH=2.2,PG=new RoundedBoxGeometry(PW,PH,.022,2,.01);
export const pageM=x=>{const e=new T.MeshStandardMaterial({color:'#fbfaf6',roughness:.85}),f=new T.MeshStandardMaterial({map:x,color:'#dcdbd8',roughness:.8,envMapIntensity:.8});return[e,e,e,e,f,e]};
export const pageMesh=x=>{const g=new T.BoxGeometry(PW,PH,.022),m=new T.Mesh(g,pageM(x));m.castShadow=m.receiveShadow=true;return m};
// drawn UI on a floating card with a soft shadow behind it
export function card(pw,ph,s,draw,{shadow=.42}={}){const c=mk(pw,ph),g=c.getContext('2d'),x=tex(c),G=new T.Group,m=new T.Mesh(new T.PlaneGeometry(pw*s,ph*s),new T.MeshBasicMaterial({map:x,transparent:true,side:T.DoubleSide})),d=new T.Mesh(new T.PlaneGeometry(pw*s*1.72,ph*s*1.72),new T.MeshBasicMaterial({map:SHD,transparent:true,opacity:shadow,depthWrite:false}));x.generateMipmaps=true;d.position.set(.1,-.22,-.25);G.add(d,m);m.renderOrder=2;G.face=m;G.shade=d;G.up_=t=>{g.clearRect(0,0,pw,ph);draw(g,t);x.needsUpdate=true};
 G.at=(u,v,z=0)=>{G.updateMatrixWorld();return m.localToWorld(V((u-pw/2)*s,(ph/2-v)*s,z))};return G}
export const frame=(g,a,b,c=WHITE)=>{rr(g,0,0,a,b,34,c)};
export function dots(bgc,c,n=.5){const k=mk(W,H),g=k.getContext('2d');g.fillStyle=bgc;g.fillRect(0,0,W,H);const d=g.createRadialGradient(W*.62,H*.4,100,W*.6,H*.5,1200);d.addColorStop(0,'rgba(255,255,255,.13)');d.addColorStop(1,'rgba(0,0,0,.14)');g.fillStyle=d;g.fillRect(0,0,W,H);g.fillStyle=c;for(let y=30;y<H;y+=60)for(let x=30;x<W;x+=60){g.globalAlpha=n;g.beginPath();g.arc(x,y,2.2,0,7);g.fill()}return tex(k)}
// light dust ribbon for the dark opening and close
export function ribbon(s,n=3200){const r=rng(3),p=new Float32Array(n*3),c=new Float32Array(n*3),D=[],a=new T.Color('#5E86B8'),b=new T.Color(ACCENT);for(let i=0;i<n;i++){const u=r(),v=(r()+r()+r()-1.5)/1.5;D.push([u,v,r()*6.28,.4+r()]);const q=a.clone().lerp(b,r()<.16?1:0).multiplyScalar(.75+r()*1.1);c.set([q.r,q.g,q.b],i*3)}
 const g=new T.BufferGeometry;g.setAttribute('position',new T.BufferAttribute(p,3));g.setAttribute('color',new T.BufferAttribute(c,3));const m=new T.Points(g,new T.PointsMaterial({size:.3,fog:false,map:GLOW,vertexColors:true,transparent:true,depthWrite:false,blending:T.AdditiveBlending}));m.frustumCulled=false;s.add(m);
 return(t,hit=0)=>{D.forEach(([u,v,f,k],i)=>{const x=(u*34+t*k*.5)%34-17,y=Math.sin(x*.3+t*.35)*2.1+v*(1.3+1.2*Math.sin(x*.21+2+t*.2))+Math.sin(t*k+f)*.12,z=-6+Math.cos(x*.26+t*.3)*2.4+v*2,q=hit*Math.exp(-(x*x+y*y)*.02)*2.2,l=Math.hypot(x,y)||1;p[i*3]=x+x/l*q;p[i*3+1]=y+y/l*q;p[i*3+2]=z+q*.6});g.attributes.position.needsUpdate=true}}
/* ---------- director ----------
 S: scenes in order, each {a:start, o:world(), upd(t), over(g,t)}.   TR[k]: how scene k enters:
 ['cut'] | ['push',dx,dy,.26] | ['iris',.34] (opens from the ball of the scene before).   VIG[k]: dark edge 0-1. */
export function direct(S,TR,VIG=[]){
  const A_=mk(W,H),ga=A_.getContext('2d'),B_=mk(W,H),gb=B_.getContext('2d');
  const VG=(()=>{const c=mk(W,H),g=c.getContext('2d'),d=g.createRadialGradient(W/2,H/2,H*.55,W/2,H/2,H*1.12);d.addColorStop(0,'rgba(8,12,22,0)');d.addColorStop(1,'rgba(8,12,22,.34)');g.fillStyle=d;g.fillRect(0,0,W,H);return c})();
  function one(k,t,g){const s=S[k];s.upd(t);R.render(s.o.s,s.o.cam);g.globalAlpha=1;g.filter='none';g.setTransform(1,0,0,1,0,0);g.drawImage(R.domElement,0,0);s.over(g,t);g.globalAlpha=1;g.filter='none'}
  const scr=(s)=>{const v=s.o.ball.position.clone().project(s.o.cam);return[(v.x+1)/2*W,(1-v.y)/2*H]};
  function draw(t,g){let k=0;while(k+1<S.length&&t>=S[k+1].a-((TR[k+1]||[])[0]=='cut'?0:(TR[k+1].at(-1))/2))k++;const tr=TR[k],d=tr&&tr[0]!='cut'?tr.at(-1):0,u=d?cl((t-(S[k].a-d/2))/d):1;
   if(u>=1)one(k,t,g);else{one(k-1,t,ga);const c=scr(S[k-1]);one(k,t,gb);g.setTransform(1,0,0,1,0,0);const e=io(u);
    if(tr[0]=='push'){const[,dx,dy]=tr;g.drawImage(A_,dx*e*W,dy*e*H);g.drawImage(B_,-dx*(1-e)*W,-dy*(1-e)*H)}
    else if(tr[0]=='iris'){g.drawImage(A_,0,0);g.save();const r=Math.pow(u,1.7)*2300;g.beginPath();g.arc(cl(c[0],0,W),cl(c[1],0,H),r+26,0,7);g.fillStyle=ACCENT;g.fill();g.beginPath();g.arc(cl(c[0],0,W),cl(c[1],0,H),r,0,7);g.clip();g.drawImage(B_,0,0);g.restore()}}
   g.globalAlpha=VIG[k]??.6;g.drawImage(VG,0,0);g.globalAlpha=1;const f=Math.max(1-cl(t/.22),cl((t-(DUR-.28))/.26));if(f>0){g.fillStyle=`rgba(8,12,20,${f})`;g.fillRect(0,0,W,H)}}
  const C=mk(W,H),gc=C.getContext('2d');
  // n moments inside one frame are averaged: real motion blur (half-open shutter)
  return(t,ctx,n=1,fps=60)=>{if(n>1&&S.some((q,k)=>TR[k]&&TR[k][0]!='cut'&&Math.abs(t-q.a)<TR[k].at(-1)/2+.02))n*=3; // fast slides need more samples
   for(let i=0;i<n;i++){draw(cl(t+i/n*.55/fps*1,0,DUR-.0001),gc);ctx.globalAlpha=1/(i+1);ctx.drawImage(C,0,0)}ctx.globalAlpha=1}}
