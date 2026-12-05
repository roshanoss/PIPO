// A short two-note chime for the reveal, synthesized with Web Audio (no
// assets). Browsers only allow audio after a user gesture; callers check that.

let context: AudioContext | undefined;

export function canAutoplay(): boolean {
  if (typeof navigator === "undefined") return false;
  return navigator.userActivation?.hasBeenActive ?? false;
}

export function playChime(): void {
  if (typeof window === "undefined" || !("AudioContext" in window)) return;
  context ??= new AudioContext();
  const ctx = context;
  if (ctx.state === "suspended") void ctx.resume();

  // E6 then B6: a bright, short "ding-ding".
  [
    { freq: 1318.5, at: 0 },
    { freq: 1975.5, at: 0.12 },
  ].forEach(({ freq, at }) => {
    const start = ctx.currentTime + at;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = freq;
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(0.12, start + 0.01);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.6);
    osc.connect(gain).connect(ctx.destination);
    osc.start(start);
    osc.stop(start + 0.65);
  });
}
