// 20 ms mono frames at 16 kHz. Preserve fractional phase across Web Audio blocks.
class Capture extends AudioWorkletProcessor {
 constructor(){super();this.phase=0;this.sum=0;this.n=0;this.frame=new Int16Array(320);this.pos=0}
 process(inputs){
  const input=inputs[0]?.[0];
  if(input)for(const sample of input){
   this.phase+=16000;this.sum+=sample;this.n++;
   if(this.phase>=sampleRate){
    this.phase-=sampleRate;
    this.frame[this.pos++]=Math.max(-32768,Math.min(32767,this.sum/this.n*32767));
    this.n=0;this.sum=0;
    if(this.pos===320){
     this.port.postMessage(this.frame,[this.frame.buffer]);
     this.frame=new Int16Array(320);this.pos=0;
    }
   }
  }
  return true;
 }
}
registerProcessor('vox-capture',Capture);
