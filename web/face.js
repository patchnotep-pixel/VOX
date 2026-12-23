'use strict';
// Eye units follow the two source PDFs. The eye centres are 280 units apart.
const voxFace=(()=>{
 const canvas=document.querySelector('canvas'),g=canvas.getContext('2d'),hands=new Image();
 hands.src='hands.webp';
 // widths, heights, arch, tilt, eye offsets, gaze, brightness and hand lift
 const neutral=[100,200,100,200,0,0,0,0,0,0,1,0];
 const expressions={
  idle:neutral,blink:[100,17,100,17,0,0,0,0,0,0,1,0],
  wake:[112,224,112,224,0,0,0,0,0,-25,1,22],
  listening:[104,213,104,213,0,0,-3,3,0,-8,1,6],
  thinking:[95,157,100,178,0,-.09,12,-10,34,-29,.96,0],
  speaking:[106,187,106,187,0,0,0,0,0,-4,1,11],
  working:[103,152,103,152,0,.14,0,0,0,28,.98,16],
  looking:[101,189,101,189,0,0,0,0,0,-9,1,0],
  sleeping:[110,19,110,19,-13,0,0,0,0,42,.52,-22],
  happy:[119,37,119,37,40,0,0,0,0,-5,1,18],
  sad:[105,118,105,118,7,-.37,0,0,0,30,.77,-11],
  angry:[126,80,126,80,0,.44,0,0,0,15,.99,10],
  surprised:[127,238,127,238,0,0,0,0,0,-16,1,25],
  confused:[90,110,117,209,0,-.19,15,-13,-13,-6,1,6],
  skeptical:[114,52,102,150,0,.11,9,-23,18,0,.94,0],
  bored:[109,58,109,58,0,0,0,0,-28,21,.78,-6],
  tired:[102,83,102,76,6,-.08,4,10,0,36,.65,-17],
  curious:[104,215,93,166,0,-.06,-18,12,25,-15,1,18],
  laughing:[125,41,125,41,51,0,0,0,0,-12,1,16],
  booting:[77,111,77,111,0,0,0,0,0,10,.85,-5],
  connecting:[79,79,79,79,0,0,0,0,0,0,.9,0],
  disconnected:[102,24,102,24,0,-.19,13,13,0,20,.49,-18],
  success:[116,37,111,175,13,0,0,0,0,-9,1,22],
  error:[107,61,107,61,0,-.27,0,0,0,11,.8,-8],
  confirmation:[102,198,99,160,0,-.05,-17,11,0,0,1,10],
  muted:[100,174,100,174,0,0,0,0,0,7,.9,-4],
  shutdown:[2,2,2,2,0,0,0,0,0,15,0,-50]
 };
 let state='booting',since=performance.now(),last=since,blinkAt=since+2500,lookAt=0;
 const pose=[10,7,10,7,0,0,0,0,0,20,.02,-30];
 let gazeX=0,gazeY=0,vx=0,vy=0,until=0,level=0,energy=0;
 const slow=matchMedia('(prefers-reduced-motion: reduce)').matches;
 const lerp=(a,b,n)=>a+(b-a)*n;
 const sin=Math.sin,cos=Math.cos,pi=Math.PI;
 function set(s){
   if(!expressions[s]||s===state)return;
   state=s;since=performance.now();canvas.dataset.state=s;
 }
 function drawEye(x,y,w,h,bend,turn,light){
   g.save();g.translate(x,y);g.rotate(turn);
   const r=Math.min(w,h)/2;
   g.beginPath();
   for(let i=0;i<4;i++){
     const cx=(i===0||i===3?1:-1)*(w/2-r),cy=(i<2?1:-1)*(h/2-r);
     for(let j=0;j<=20;j++){
       const a=(i+j/20)*pi/2,dx=cx+r*cos(a),dy=cy+r*sin(a);
       // The arch blends continuously from the exact capsule to a smiling crescent.
       const py=dy+bend*(2*dx*dx/(w*w/4)-1)*.62;
       if(!i&&!j)g.moveTo(dx,py);else g.lineTo(dx,py);
     }
     const ex=cx+r*cos((i+1)*pi/2),ey=cy+r*sin((i+1)*pi/2);
     if(i===0||i===2)for(let j=1;j<25;j++){
       const dx=ex*(1-2*j/25);
       g.lineTo(dx,ey+bend*(2*dx*dx/(w*w/4)-1)*.62);
     }
   }
   g.closePath();
   const grad=g.createLinearGradient(0,-100,0,100);
   grad.addColorStop(0,'#00c7ff');grad.addColorStop(.50,'#0081ff');grad.addColorStop(1,'#003bff');
   g.globalAlpha=Math.max(0,Math.min(1,light));g.fillStyle=grad;g.fill();g.restore();
 }
 function tick(ms){
   requestAnimationFrame(tick);
   if(document.hidden||ms-last<(slow?31:13))return;
   const dt=Math.min(64,ms-last),t=ms/1000,u=(ms-since)/1000;
   last=ms;
   const pixelRatio=Math.min(3,devicePixelRatio||1);
   let width=Math.round(canvas.clientWidth*pixelRatio),height=Math.round(canvas.clientHeight*pixelRatio);
   if(!width||!height)return;
   if(width!==canvas.width||height!==canvas.height){canvas.width=width;canvas.height=height}
   g.setTransform(width/760,0,0,height/610,0,0);g.clearRect(0,0,760,610);
   let target=expressions[state].slice();
   const motion=slow?.22:1;
   const breath=sin(2.08*t)*motion;
   energy=lerp(energy,level,1-Math.exp(-dt/70));
   if(ms>lookAt&&ms>until){
     lookAt=ms+1900+Math.random()*2950;
     gazeX=(Math.random()-.5)*39;gazeY=(Math.random()-.5)*21;
   }
   if(['idle','muted','listening'].includes(state)){target[8]+=gazeX*motion;target[9]+=gazeY*motion}
   if(state==='looking'){target[8]=sin(2.5*u)*65*motion;target[9]=sin(3*u)*18*motion}
   if(state==='thinking'){target[8]+=sin(3.4*u)*16*motion;target[7]+=sin(4*u)*6}
   if(state==='working'){target[8]+=sin(5*u)*24*motion;target[9]+=cos(9*u)*4}
   if(state==='booting'){target[1]=target[3]=8+186*Math.min(1,u*1.8)}
   if(state==='connecting'){target[6]=sin(u*5)*26*motion;target[7]=sin(u*5-1.3)*26*motion}
   if(state==='laughing')target[9]+=Math.abs(sin(10*u))*25*motion;
   if(state==='error'||state==='angry')target[8]+=sin(30*u)*Math.exp(-u*3.3)*35*motion;
   if(state==='tired'){target[1]+=21*breath;target[3]+=21*breath}
   if(state==='sleeping'){target[9]+=sin(t*1.55)*10*motion;target[10]+=.08*breath}
   if(state==='wake'||state==='surprised'||state==='success')target[9]-=sin(Math.min(pi,u*7))*26*motion;
   if(state==='listening'||state==='speaking'){
     target[1]+=energy*35;target[3]+=energy*35;
     target[9]-=energy*16;target[0]+=energy*9;target[2]+=energy*9;
   }
   for(let i=0;i<pose.length;i++)pose[i]=lerp(pose[i],target[i],1-Math.exp(-dt/(state==='blink'?26:state==='shutdown'?175:105)));
   const canBlink=!['sleeping','blink','shutdown','connecting','happy','laughing','booting'].includes(state);
   let blink=0;
   if(ms>=blinkAt){
     if(ms>blinkAt+195)blinkAt=ms+2600+Math.random()*3800;
     else if(canBlink)blink=Math.sin(pi*(ms-blinkAt)/195)**2;
   }
   const [wl,hl,wr,hr,bend,turn,yl,yr,x,y,light,raise]=pose;
   const center=211+breath*5+y;
   drawEye(240+x,center+yl,wl,lerp(hl,17,blink),bend,turn,light);
   drawEye(520+x,center+yr,wr,lerp(hr,17,blink),bend,-turn,light);
   if(hands.naturalWidth)for(const s of [-1,1]){
     const typing=state==='working'?Math.pow(Math.max(0,sin(t*13+s*1.36)),2)*29*motion:0;
     const gesture=state==='speaking'?energy*(s===1?26:13):0;
     g.save();g.globalAlpha=Math.min(1,light*1.1);g.translate(380+s*182+x*.22,455+breath*4+sin(2*t+s)*4*motion-raise+typing-gesture);
     g.rotate((sin(t*1.8+s)*.035+typing*.003*s)*motion);
     g.drawImage(hands,s<0?330:914,535,450,305,-137,-93,274,186);
     g.restore();
   }
 }
 requestAnimationFrame(tick);
 return {set,get state(){return state},names:Object.keys(expressions),
   react(v){level=Math.max(0,Math.min(1,v))},
   look(x,y){gazeX=x*49;gazeY=y*32;until=performance.now()+1300;lookAt=until}
 };
})();
