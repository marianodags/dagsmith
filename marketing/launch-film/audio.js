// Effects of the Dagsmith film. Each cue uses the same word time as the picture.
import {publish,hz,w} from './sound.js';
publish(({N,S,whoosh,pop,tick,chime,boom,flap})=>{
 boom(.1,.25);for(let i=0;i<12;i++)tick(.2+i*.1,.05,(i%3-1)*.4);S(2.55,92,1.7,.16,{type:'sawtooth',f2:58,cut:500,wet:.4});whoosh(4.8,.3);
 boom(5,.8);N(5,6.1,'highpass',6500,2500,.6,.14,{peak:.02,wet:.5});chime(5.05,hz(72),.14);chime(5.1,hz(79),.1);
 [6.55,9.55,20.3,25.3,28.9,36.2,40.7,46.1,52.5].forEach((t,i)=>whoosh(t,.2,i%2?.3:-.3));[14.6,49.3,55.9].forEach(t=>whoosh(t,.26));
 [0,1,2].forEach(i=>pop(7+i*.16,560+i*80,.11,.3));
 const a=w(4,6),b=w(4,12)+.35;for(let i=0;i<30;i++)tick(a+(b-a)*i/30,.05,.25);pop(w(4,12)+.45,520,.15,.3);
 for(let i=0;i<20;i++)pop(14.7+i*.045,420+i*28,.05,(i%7-3)*.12);[w(5,6),w(5,7),w(5,8),w(5,9)].forEach((t,i)=>chime(t,hz([72,76,79,84][i]),.14));
 [w(6,8)-.2,w(6,9)+.05,w(6,12),w(6,14)].forEach((t,i)=>{tick(t+.15,.1,.3);chime(t+.18,hz([76,79,81,84][i]),.08,.3)});
 for(let i=0;i<16;i++)tick(25.45+i*.1,.05,(i%5-2)*.2);chime(w(7,8),hz(84),.14,.3);pop(w(7,8)-.05,600,.12,.3);
 whoosh(w(8,5),.16,.4);const up=w(8,8)-.15;boom(up,.7);S(up,880,.7,.12,{type:'sawtooth',f2:180,cut:2600,wet:.3});whoosh(w(8,12),.2,.4);pop(w(8,14)+.1,300,.2,.3);chime(w(8,15),hz(79),.13);chime(w(8,18),hz(84),.12);
 for(let i=0;i<14;i++)pop(36.55+i*.085,300+(i*97)%260,.07,.2);for(let i=0;i<9;i++)tick(w(9,5)+i*.07,.07,-.3);chime(w(9,8),hz(84),.15,-.3);boom(w(9,8)-.02,.25);
 pop(w(10,7),240,.2,-.4);S(w(10,7)+.05,740,.18,.09,{type:'square',cut:1500});S(w(10,7)+.3,590,.22,.09,{type:'square',cut:1500});boom(w(10,10),.3);S(w(10,10)+.05,740,.18,.09,{type:'square',cut:1500});S(w(10,12),220,.7,.16,{type:'triangle',f2:55});
 [w(11,2),w(11,4)].forEach((t,i)=>{tick(t,.1,.3);chime(t,hz(76+i*3),.1,.3)});S(w(11,6),180,.25,.2,{type:'square',cut:600,pan:.3});
 const h=w(12,6)+.05;whoosh(h,.2);boom(h,.7);chime(h+.02,hz(79),.16);chime(h+.1,hz(84),.14);
 [w(13,1),w(13,3),w(13,5)].forEach((t,i)=>pop(t,380+i*130,.18,(i-1)*.3));
 const d=w(14,4)-.1;chime(d,hz(84),.15,-.3);boom(d,.25);pop(w(14,4)+.45,520,.09)});
