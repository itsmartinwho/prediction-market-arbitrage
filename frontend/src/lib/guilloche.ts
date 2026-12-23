// The fine curves on banknotes: a point runs round a circle while its distance
// from the middle swings, many times over, each time a little turned.

export function seeded(text: string): () => number {
  let h = 2166136261;
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619);
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822507);
    h = Math.imul(h ^ (h >>> 13), 3266489909);
    h ^= h >>> 16;
    return (h >>> 0) / 4294967296;
  };
}

const n1 = (x: number) => x.toFixed(1);

/** One closed rosette line. `petals` swings per turn, `depth` 0..1. */
function ring(cx: number, cy: number, radius: number, depth: number, petals: number, phase: number, squash: number): string {
  const steps = petals * 10;
  let d = "";
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * Math.PI * 2;
    const r = radius * (1 - depth / 2 + (depth / 2) * Math.cos(petals * a + phase));
    d += `${i ? "L" : "M"}${n1(cx + r * Math.cos(a))} ${n1(cy + r * Math.sin(a) * squash)}`;
  }
  return `${d}Z`;
}

export function rosette(seed: string, cx: number, cy: number, radius: number, squash = 1): string[] {
  const random = seeded(seed);
  const petals = 8 + Math.floor(random() * 9);
  const lines = 9;
  const depth = 0.34 + random() * 0.2;
  const out: string[] = [];
  for (let i = 0; i < lines; i++) out.push(ring(cx, cy, radius, depth, petals, (i / lines) * Math.PI * 2, squash));
  const inner = petals + 5 + Math.floor(random() * 6);
  for (let i = 0; i < 6; i++) out.push(ring(cx, cy, radius * 0.6, 0.5, inner, (i / 6) * Math.PI * 2, squash));
  return out;
}

/** A band of interwoven waves from x0 to x1 around y. */
export function band(seed: string, x0: number, x1: number, y: number, height: number, lines = 10): string[] {
  const random = seeded(seed);
  const waves = Math.max(4, Math.round((x1 - x0) / (60 + random() * 40)));
  const beat = 1 + Math.floor(random() * 3);
  const steps = waves * 14;
  const out: string[] = [];
  for (let k = 0; k < lines; k++) {
    const phase = (k / lines) * Math.PI * 2;
    let d = "";
    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const envelope = 0.55 + 0.45 * Math.cos(beat * 2 * Math.PI * t);
      const v = Math.sin(waves * 2 * Math.PI * t + phase) * envelope;
      d += `${i ? "L" : "M"}${n1(x0 + (x1 - x0) * t)} ${n1(y + (v * height) / 2)}`;
    }
    out.push(d);
  }
  return out;
}
