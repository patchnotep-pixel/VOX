// 마이크 소리를 16kHz 모노 20ms 조각으로 바꾼다. 줄이기 전에 저역 통과 필터로 겹침 잡음을 없앤다.
class Mic extends AudioWorkletProcessor {
  constructor() {
    super();
    const fc = Math.min(.45, 7200 / sampleRate), n = 31;
    this.taps = Array.from({length: n}, (_, i) => {
      const k = i - (n - 1) / 2, w = .54 - .46 * Math.cos(2 * Math.PI * i / (n - 1));
      return w * (k ? Math.sin(2 * Math.PI * fc * k) / (Math.PI * k) : 2 * fc);
    });
    const sum = this.taps.reduce((a, b) => a + b);
    this.taps = this.taps.map(t => t / sum);
    this.ring = new Float32Array(n); this.at = 0; this.phase = 0;
    this.out = new Int16Array(320); this.n = 0;
  }
  process([input]) {
    const x = input[0];
    if (!x) return true;
    const size = this.ring.length;
    for (let i = 0; i < x.length; i++) {
      this.ring[this.at] = x[i]; this.at = (this.at + 1) % size;
      this.phase += 16000;
      if (this.phase < sampleRate) continue;
      this.phase -= sampleRate;
      let s = 0;
      for (let k = 0; k < size; k++) s += this.taps[k] * this.ring[(this.at + k) % size];
      this.out[this.n++] = Math.max(-32768, Math.min(32767, s * 32767));
      if (this.n === 320) { this.port.postMessage(this.out, [this.out.buffer]); this.out = new Int16Array(320); this.n = 0; }
    }
    return true;
  }
}
registerProcessor('vox-mic', Mic);
