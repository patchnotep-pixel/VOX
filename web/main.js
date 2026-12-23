'use strict';
(()=>{
const $=s=>document.querySelector(s),face=voxFace,stage=$('#stage'),caption=$('#caption');
const wait=ms=>new Promise(done=>setTimeout(done,ms)),now=()=>performance.now();
let mode='',linked=false,online=false,quiet=false,asleep=false,busy=false,pending=null,status={},last=now(),hintTimer,activeUntil=0;
let ctx,stream,worklet,source,playing,playID=0,started=false,loaded=false,session=0,hearing=false;
const matchWake=/^\s*(?:hey|hay|hei|해이|헤이|헤|헤에이|헤잇|에이|해이이)[\s,!.，-]*(?:vox|fox|box|voks|vokes|폭스|복스|벅스|박스|보이스|복쓰|복수|복즈|폭쓰|폭수|폭즈|복시|복쑤|보크스|복스야|브록스)(?:야)?[\s,!.?:，-]*/i;
function show(name){
 mode=name;stage.dataset.mode=name;
 for(const id of ['commands','composer','pair','approval','preview'])$('#'+id).hidden=id!==name;
 $('#face').disabled=!linked||name==='approval';
 $('#sound').hidden=!linked;
}
function say(text='',hint=false,ms=0){
 clearTimeout(hintTimer);caption.textContent=text;caption.classList.toggle('hint',hint);
 caption.scrollTop=0;stage.classList.toggle('long',text.length>46||text.split('\n').length>2);
 if(ms)hintTimer=setTimeout(()=>say(),ms);
}
function fit(){
 const v=window.visualViewport;
 if(!v)return;
 stage.style.height=v.height+'px';stage.style.top=v.offsetTop+'px';
 stage.classList.toggle('compact',v.height<innerHeight*.77||v.height<270);
}
window.visualViewport?.addEventListener('resize',fit);
window.visualViewport?.addEventListener('scroll',fit);fit();
if(new URLSearchParams(location.search).has('preview')||location.protocol==='file:'){
 show('preview');let i=0;
 function change(by){i=(i+by+face.names.length)%face.names.length;face.set(face.names[i]);$('output').textContent=(i+1)+' / 27    '+face.names[i]}
 $('#next').onclick=()=>change(1);$('#prev').onclick=()=>change(-1);
 window.onkeydown=e=>change(e.key==='ArrowLeft'?-1:1);change(0);return;
}
function resting(){
 last=now();
 face.set(!online?'disconnected':asleep?'sleeping':!stream?'muted':activeUntil>now()?'listening':'idle');
}
function failure(e){
 if(!linked)return;
 face.set(online?'error':'disconnected');say(e.message||'다시 시도해 줘.');last=now();
}
async function api(path,data={},bytes=false){
 const control=new AbortController();
 const timer=setTimeout(()=>control.abort(),path==='decision'?230000:path==='plan'?99000:path==='tts'?22000:path==='asr'?15000:7000);
 let r;
 try{
  r=await fetch('/'+path,{signal:control.signal,method:'POST',headers:{'X-Vox':'1','Content-Type':data instanceof ArrayBuffer?'application/octet-stream':'application/json'},body:data instanceof ArrayBuffer?data:JSON.stringify(data),cache:'no-store'});
 }catch(e){
  if(e.name==='AbortError')throw new Error(path==='decision'?'응답이 늦어지고 있어. 다시 시키기 전에 PC에서 결과를 확인해 줘.':'응답 시간이 지났어. 잠시 후 다시 말해 줘.');
  online=false;throw new Error('PC와 연결이 끊겼어. 인터넷과 PC의 최신 접속 주소를 확인해 줘.')
 }finally{clearTimeout(timer)}
 online=true;
 if(r.status===401){
  linked=false;stopAudio();stopMic();show('pair');face.set('idle');say();throw new Error('PIN을 입력해 줘.');
 }
 if(!r.ok){
  let msg='요청을 처리하지 못했어.';
  try{msg=(await r.json()).error||msg}catch{}
  throw new Error(msg);
 }
 return bytes?r.arrayBuffer():r.json();
}
async function connect(code){
 face.set('connecting');
 try{
  if(code)await api('pair',{code});
  status=await api('status');linked=true;show('commands');asleep=false;stage.classList.remove('asleep');
  face.set('wake');last=now();
  say(status.stt==='loading'?'목소리를 준비하고 있어.':status.stt==='ready'?'마이크를 켜고 “Hey, Vox”라고 불러 줘.':'키보드로 말해 줘.',true,6500);
 }catch(e){show('pair');face.set(online?'idle':'disconnected');if(code||!online)say(e.message,true,6500)}
}
$('#pair').onsubmit=e=>{e.preventDefault();let val=$('#code').value;$('#code').value='';connect(val)};
setTimeout(()=>connect(),620);
let polling=false;
setInterval(async()=>{
 if(polling||!linked||document.hidden)return;
 polling=true;
 const old=online,was=status.stt;
 try{
  status=await api('status');
  if(!old&&!busy){resting();say('다시 연결됐어.',true,2500)}
  if(was==='loading'&&status.stt==='ready'&&!busy&&!stream)say('이제 마이크를 켤 수 있어.',true,4500);
 }catch(e){if(!busy)failure(e)}finally{polling=false}
},5500);
function audio(){
 if(!ctx)ctx=new (window.AudioContext||window.webkitAudioContext)();
 if(ctx.state!=='running')ctx.resume().catch(()=>{});
 return ctx;
}
function chirp(){
 if(!ctx||quiet)return;
 const o=ctx.createOscillator(),gain=ctx.createGain(),t=ctx.currentTime;
 o.frequency.setValueAtTime(587,t);o.frequency.exponentialRampToValueAtTime(880,t+.115);
 gain.gain.setValueAtTime(.001,t);gain.gain.exponentialRampToValueAtTime(.055,t+.03);gain.gain.exponentialRampToValueAtTime(.001,t+.18);
 o.connect(gain);gain.connect(ctx.destination);o.start();o.stop(t+.2);
}
function stopAudio(){
 playID++;
 if(playing){try{playing.stop()}catch{}playing=null}
 if(window.speechSynthesis)window.speechSynthesis.cancel();
 face.react(0);
}
$('#sound').onclick=()=>{
 quiet=!quiet;$('#sound').classList.toggle('quiet',quiet);
 $('#sound').setAttribute('aria-label',quiet?'목소리 켜기':'목소리 끄기');
 if(quiet)stopAudio();else{audio();chirp()}
};
async function speak(text){
 if(quiet||!text||document.hidden)return;
 const id=++playID;const short=text.length>220?text.slice(0,202)+'… 나머지는 화면에서 확인해 줘.':text;
 if(status.tts==='ready'&&ctx){
  try{
   const wave=await api('tts',{text:short},true);
   const buffer=await ctx.decodeAudioData(wave);
   if(id!==playID||quiet||document.hidden)return;
   if(ctx.state!=='running')throw Error('audio suspended');
   face.set('speaking');
   await new Promise(done=>{
    const clip=ctx.createBufferSource(),meter=ctx.createAnalyser(),data=new Float32Array(512);
    playing=clip;meter.fftSize=512;clip.buffer=buffer;clip.connect(meter);meter.connect(ctx.destination);
    function read(){
     if(clip!==playing)return;
     meter.getFloatTimeDomainData(data);let sum=0;for(let v of data)sum+=v*v;
     face.react(Math.sqrt(sum/data.length)*6);requestAnimationFrame(read);
    }
    const timer=setTimeout(()=>{try{clip.stop()}catch{}done()},buffer.duration*1000+1600);
    clip.onended=()=>{clearTimeout(timer);if(playing===clip)playing=null;face.react(0);done()};
    clip.start();read();
   });
   return;
  }catch(e){if(id!==playID)return}
 }
 if(!('speechSynthesis' in window)||id!==playID||!linked)return;
 // Use a device voice only if available. Word boundary callbacks are the fallback signal.
 const local=speechSynthesis.getVoices().find(v=>v.lang.startsWith('ko')&&v.localService);
 if(!local)return;
 const utter=new SpeechSynthesisUtterance(short);utter.voice=local;utter.lang='ko-KR';
 await new Promise(done=>{
  const timer=setTimeout(()=>{if(id===playID)speechSynthesis.cancel();done()},Math.min(50000,2500+short.length*230));
  utter.onstart=()=>face.set('speaking');
  utter.onboundary=()=>{face.react(.75);setTimeout(()=>face.react(0),120)};
  utter.onend=utter.onerror=()=>{clearTimeout(timer);face.react(0);done()};
  speechSynthesis.speak(utter);
 });
}
let approvalTimer;
async function process(path,body){
 if(!linked||busy)return;
 busy=true;last=now();resetFrames();face.react(0);activeUntil=0;
 face.set(path==='plan'?'thinking':'working');
 say(path==='plan'?body.text:(body.approve?'작업 중…':''),true);
 try{
  const [result]=await Promise.all([api(path,body),wait(380)]);
  if(!linked)return;
  if(result.id){
   pending=result.id;
   $('#steps').textContent=result.steps.map((s,i)=>result.steps.length>1?(i+1)+'. '+s:s).join('\n');
   $('#steps').scrollTop=0;$('#warning').textContent=result.warning;
   say();show('approval');face.set('confirmation');
   approvalTimer=setTimeout(()=>decide(false),118000);
   return;
  }
  face.set(result.state);say(result.reply);
  if(body.approve!==false){
   await wait(560);await speak(result.reply);
   if(linked)face.set(result.state==='idle'?'happy':result.state);
  }
  if(stream)activeUntil=now()+8500;
 }catch(e){failure(e)}finally{last=now();busy=false;resetFrames()}
}
function decide(approve){
 if(!pending||busy)return;
 clearTimeout(approvalTimer);const id=pending;pending=null;show('commands');
 audio();process('decision',{id,approve});
}
$('#allow').onclick=()=>decide(true);$('#cancel').onclick=()=>decide(false);
function wake(){
 asleep=false;stage.classList.remove('asleep');activeUntil=now()+10000;
 last=now();face.set('wake');say('듣고 있어.',true,3800);chirp();
 setTimeout(()=>{if(!busy&&mode==='commands'&&stream&&face.state==='wake')face.set('listening')},410);
}
function sleep(){
 stopAudio();asleep=true;activeUntil=0;resetFrames();stage.classList.add('asleep');face.set('sleeping');
 say(stream?'“Hey, Vox”로 깨워 줘.':'눈을 탭해서 깨워 줘.',true,3500);
}
let holdTimer,held=false;
$('#sleep').addEventListener('pointerdown',()=>{
 held=false;
 if(busy)return;
 holdTimer=setTimeout(async()=>{
  if(busy||mode!=='commands')return;
  held=true;stopMic();stopAudio();face.set('shutdown');say('연결 해제 중…',true);
  try{
   await Promise.all([api('unpair'),wait(950)]);
   linked=false;asleep=false;stage.classList.remove('asleep');show('pair');face.set('idle');say();
  }catch(e){failure(e)}
 },1600);
});
for(const name of ['pointerup','pointercancel','pointerleave'])$('#sleep').addEventListener(name,()=>clearTimeout(holdTimer));
$('#sleep').onclick=()=>{if(held)return;if(!busy){if(asleep){if(stream)wake();else{asleep=false;stage.classList.remove('asleep');resting();say()}}else sleep()}};
$('#type').onclick=()=>{
 if(busy)return;
 asleep=false;stage.classList.remove('asleep');audio();say();resetFrames();show('composer');face.set('curious');$('#question').focus();
};
$('#back').onclick=()=>{$('#question').blur();show('commands');resting()};
$('#composer').onsubmit=e=>{
 e.preventDefault();const q=$('#question').value.trim();if(!q||busy)return;
 $('#question').value='';$('#question').blur();audio();show('commands');process('plan',{text:q});
};
let pre=[],frames=[],talk=0,silence=0,noise=.002,segment=0,partial=false,inFlight=false,triggered=false;
function resetFrames(){
 face.react(0);for(const b of $('#bars').querySelectorAll('i'))b.style.height='';
 pre=[];frames=[];talk=silence=0;hearing=false;segment++;partial=false;triggered=false;
}
function asBuffer(list){
 const combined=new Int16Array(list.length*320);
 list.forEach((chunk,i)=>combined.set(chunk,i*320));return combined.buffer;
}
async function recognize(final){
 const turn=segment,sess=session;
 const buffer=asBuffer(frames),direct=activeUntil>now()&&!asleep;
 if(final){inFlight=true;hearing=false;face.react(0);if(direct)face.set('thinking')}
 else partial=true;
 try{
  const {text}=await api('asr',buffer);
  if(turn!==segment||sess!==session||!stream||mode!=='commands'||busy||(!final&&inFlight))return;
  const called=matchWake.test(text);
  if(!final){
   if(called&&!direct&&!triggered){triggered=true;asleep=false;stage.classList.remove('asleep');face.set('wake')}
   if(called||direct)say(text,true,3200);
   return;
  }
  if(!called&&!direct&&!triggered){if(asleep)face.set('sleeping');else face.set('idle');return}
  const q=text.replace(matchWake,'').trim();
  if((called||triggered)&&!q){wake();return}
  if(!q){resting();return}
  if(called){stage.classList.remove('asleep');asleep=false;face.set('wake');await wait(230)}
  if(sess!==session||!stream||mode!=='commands')return;
  if(/^(잘\s*자|자도 돼|잠들어)[.!?]?$/.test(q)){sleep();return}
  if(/^(마이크 꺼|음소거)[.!?]?$/.test(q)){stopMic();resting();return}
  process('plan',{text:q});
 }catch(e){failure(e)}finally{
  if(final){if(turn===segment)resetFrames();inFlight=false}
  else if(turn===segment)partial=false;
 }
}
function frame(data){
 if(!stream||busy||inFlight||mode!=='commands'||document.hidden)return;
 let energy=0;for(const v of data)energy+=v*v;
 const rms=Math.sqrt(energy/data.length)/32768;
 const voiced=rms>Math.max(.008,Math.min(.046,noise*3.2));
 if(!hearing&&!voiced)noise=noise*.975+rms*.025;
 if(!hearing){
  pre.push(data);if(pre.length>14)pre.shift();
  talk=voiced?talk+1:0;
  if(talk<3)return;
  hearing=true;frames=pre;pre=[];silence=0;
  if(activeUntil>now()&&!asleep){face.set('listening');say()}
 }else frames.push(data);
 if(!asleep){
  face.react(rms*12);
  frame.n=((frame.n||0)+1)%3;
  if(frame.n===0){
   $('#bars').querySelectorAll('i').forEach((b,i)=>b.style.height=(5+[6,13,18,13,6][i]*Math.min(1.45,.36+rms*16)*(.87+.17*Math.sin(now()/86+i*2)))+'px');
  }
 }
 if(voiced)silence=0;else silence++;
 if(activeUntil>now())activeUntil=now()+2700;
 if(silence>=30||frames.length>=1250){
  if(frames.length-silence<17){resetFrames();face.react(0);return}
  recognize(true);
 }else if(!partial&&frames.length>=58&&(frames.length-58)%56===0&&(frames.length<185||activeUntil>now()||triggered))recognize(false);
}
function stopMic(){
 session++;resetFrames();activeUntil=0;
 worklet?.disconnect();source?.disconnect();stream?.getTracks().forEach(t=>t.stop());
 worklet=source=stream=null;face.react(0);
 $('#mic').classList.remove('live');$('#bars').hidden=true;$('#mic').setAttribute('aria-label','마이크 켜기');
}
async function startMic(direct){
 if(started||busy||mode!=='commands')return;
 if(status.stt!=='ready'){say(status.stt==='loading'?'PC에서 음성 모델을 준비하고 있어.':'PC에서 Whisper 설치를 확인해 줘. 키보드로도 말할 수 있어.',true,4500);return}
 started=true;face.set('connecting');
 try{
  const ac=audio();
  if(!navigator.mediaDevices?.getUserMedia||!ac.audioWorklet)throw Error('https');
  const token=++session;
  const acquired=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,channelCount:1}});
  if(token!==session||document.hidden){acquired.getTracks().forEach(t=>t.stop());return}
  stream=acquired;
  if(!loaded){await ac.audioWorklet.addModule('mic.js');loaded=true}
  await ac.resume();
  if(token!==session)return;
  source=ac.createMediaStreamSource(stream);
  worklet=new AudioWorkletNode(ac,'vox-capture');
  worklet.port.onmessage=e=>frame(e.data);
  source.connect(worklet);worklet.connect(ac.destination);
  stream.getAudioTracks()[0].onended=()=>{stopMic();resting();say('마이크를 다시 켜 줘.',true)};
  $('#mic').classList.add('live');$('#bars').hidden=false;$('#mic').setAttribute('aria-label','마이크 끄기');
  asleep=false;stage.classList.remove('asleep');if(direct)wake();else{resting();say('“Hey, Vox”',true,3200)}
 }catch(e){stopMic();failure(new Error(e.message==='https'?'Safari에서 신뢰된 HTTPS 주소로 열어 줘.':'Safari의 마이크 권한과 오디오 설정을 확인해 줘.'))}
 finally{started=false}
}
$('#mic').onclick=()=>{if(stream){stopMic();if(!busy){resting();say('마이크 꺼짐',true,2200)}}else startMic(false)};
$('#face').onclick=()=>{
 if(busy){if(face.state==='speaking')stopAudio();return}
 if(mode==='composer'){$('#back').click();return}
 if(stream){audio();resetFrames();wake()}else startMic(true);
};
$('#face').onpointermove=e=>{
 const b=e.currentTarget.getBoundingClientRect();face.look(2*(e.clientX-b.left)/b.width-1,2*(e.clientY-b.top)/b.height-1);
};
document.addEventListener('visibilitychange',()=>{
 if(document.hidden){stopMic();stopAudio();face.set('shutdown')}
 else if(linked){if(pending)face.set('confirmation');else if(!busy){resting();say('마이크를 다시 켜 줘.',true,3000)}}
 else face.set('idle');
});
window.addEventListener('pagehide',()=>{stopMic();stopAudio()});
setInterval(()=>{
 if(document.hidden||!linked||!online||busy||mode!=='commands'||asleep||hearing||inFlight)return;
 const age=now()-last;
 if(activeUntil&&activeUntil<=now()){
  activeUntil=0;face.set('idle');if(caption.classList.contains('hint'))say();
 }else if(age>2200&&!['muted','idle','listening','looking','bored','tired'].includes(face.state)){
  face.set(stream?(activeUntil>now()?'listening':'idle'):'muted');
 }
 if(age>16000&&caption.textContent.length<110)say();
 if(age>180000)sleep();
 else if(age>145000)face.set('tired');
 else if(age>90000)face.set('bored');
 else if(age>25000&&age%28000<2200)face.set('looking');
 else if(face.state==='looking')face.set(stream?'idle':'muted');
},500);
})();
