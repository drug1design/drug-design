/* Decorative background network and the structure thumbnail placeholder. */

import React from "react";

function prng(seed) {
  let s = seed * 9301 + 49297;
  return () => { s = (s * 9301 + 49297) % 233280; return s / 233280; };
}

export function NetworkBackdrop({ nodes = 46, seed = 11 }) {
  const r = prng(seed);
  const pts = Array.from({ length: nodes }, () => ({ x: r() * 1600, y: r() * 900, r: 1.4 + r() * 2.2 }));
  const seen = new Set();
  const lines = [];
  pts.forEach((p, i) => {
    pts.map((q, j) => ({ j, d: (q.x - p.x) ** 2 + (q.y - p.y) ** 2 }))
      .filter((o) => o.j !== i).sort((a, b) => a.d - b.d).slice(0, 3)
      .forEach(({ j }) => {
        const k = i < j ? `${i}:${j}` : `${j}:${i}`;
        if (!seen.has(k)) { seen.add(k); lines.push([i, j]); }
      });
  });
  return (
    <svg className="dd-net" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      {lines.map(([a, b], k) => (
        <line key={k} x1={pts[a].x} y1={pts[a].y} x2={pts[b].x} y2={pts[b].y} />
      ))}
      {pts.map((p, i) => <circle key={i} cx={p.x} cy={p.y} r={p.r} style={{ animationDelay: `${(i % 7) * 0.9}s` }} />)}
    </svg>
  );
}

/* --------------------------- structure artwork -------------------------- */
/* Stand-in for the PDB thumbnails: a deterministic ribbon + ligand sketch.
   Swap it for a real <img src={...}> from your PDB renderer when you wire data. */
export function ProteinArt({ seed = 1, height = 130 }) {
  const r = prng(seed + 3);
  const strands = [];
  for (let i = 0; i < 9; i++) {
    let y = 18 + r() * 64;
    let d = `M -10 ${y.toFixed(1)}`;
    for (let x = 14; x <= 170; x += 26) {
      const ny = 20 + r() * 60;
      d += ` C ${(x - 10).toFixed(1)} ${y.toFixed(1)}, ${(x - 5).toFixed(1)} ${ny.toFixed(1)}, ${x} ${ny.toFixed(1)}`;
      y = ny;
    }
    strands.push({ d, o: 0.08 + r() * 0.22, w: 0.5 + r() * 0.9 });
  }
  const cx = 96 + r() * 22;
  const cy = 44 + r() * 14;
  const rings = [0, 1, 2].map((k) => ({ x: cx + k * 20, y: cy + (k % 2 ? 8 : -5) }));
  return (
    <div className="dd-art">
      <svg viewBox="0 0 160 100" preserveAspectRatio="xMidYMid slice" style={{ height }}>
        <defs>
          <radialGradient id={`ddg${seed}`} cx="50%" cy="45%" r="62%">
            <stop offset="0%" stopColor="#12312b" />
            <stop offset="100%" stopColor="#07100f" />
          </radialGradient>
        </defs>
        <rect width="160" height="100" fill={`url(#ddg${seed})`} />
        {strands.map((s, i) => (
          <path key={i} d={s.d} fill="none" stroke="#7fb9a9" strokeOpacity={s.o} strokeWidth={s.w} strokeLinecap="round" />
        ))}
        {rings.map((p, i) => (
          <g key={i} stroke="#e9a13b" strokeWidth="1.3" fill="none" strokeLinejoin="round" opacity="0.92">
            <path d={`M ${p.x} ${p.y - 5.4} l 4.7 2.7 v 5.4 l -4.7 2.7 l -4.7 -2.7 v -5.4 z`} />
            {i < 2 && <line x1={p.x + 4.7} y1={p.y + 1.4} x2={rings[i + 1].x - 4.7} y2={rings[i + 1].y + 1.4} />}
          </g>
        ))}
      </svg>
    </div>
  );
}

