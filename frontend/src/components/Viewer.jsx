import { useEffect, useRef, useState } from "react";

function useScript(src) {
  const [ready, setReady] = useState(!!window.$3Dmol);
  useEffect(() => {
    if (window.$3Dmol) {
      setReady(true);
      return;
    }
    const s = document.createElement("script");
    s.src = src;
    s.onload = () => setReady(true);
    document.head.appendChild(s);
  }, [src]);
  return ready;
}

export default function Viewer({ pdbId, smiles, title = "3D structure", className = "", focusResidue, compact = false }) {
  const ref = useRef(null);
  const ready = useScript("https://cdnjs.cloudflare.com/ajax/libs/3Dmol/2.4.2/3Dmol-min.js");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (!ready || !ref.current || !pdbId) return;
    let dead = false;
    ref.current.innerHTML = "";
    const v = window.$3Dmol.createViewer(ref.current, { backgroundColor: compact ? "0x0d1a17" : "0x0A151B" });
    const resizeViewer = () => {
      if (dead) return;
      v.resize();
      v.render();
    };
    const observer = typeof ResizeObserver !== "undefined"
      ? new ResizeObserver(resizeViewer)
      : null;
    if (observer) observer.observe(ref.current);
    setMsg("Loading structure...");
    fetch(`https://files.rcsb.org/download/${pdbId}.pdb`)
      .then((r) => {
        if (!r.ok) throw new Error();
        return r.text();
      })
      .then((t) => {
        if (dead) return;
        v.addModel(t, "pdb");
        v.setStyle({}, { cartoon: { color: compact ? "#71817b" : "spectrum", opacity: 0.9 } });
        v.setStyle({ hetflag: true, not: { resn: "HOH" } }, { stick: { colorscheme: "orangeCarbon", radius: 0.22 } });
        if (smiles) {
          const ligand = v.addModel(smiles, "smi");
          ligand.setStyle({}, { stick: { colorscheme: "cyanCarbon", radius: 0.16 } });
        }
        if (focusResidue) v.setStyle({ resn: focusResidue }, { stick: { colorscheme: "whiteCarbon", radius: 0.25 } });
        v.zoomTo(focusResidue ? { resn: focusResidue } : {}, compact ? 1.25 : 0.78);
        v.render();
        window.requestAnimationFrame(() => {
          v.resize();
          v.render();
        });
        setMsg("");
      })
      .catch(() => !dead && setMsg("Failed to load structure from PDB."));
    return () => {
      dead = true;
      if (observer) observer.disconnect();
    };
  }, [ready, pdbId]);

  if (!pdbId) return <p className="note">No PDB ID associated with this protein.</p>;

  return (
    <div className={className}>
      <div id="viewer" ref={ref} role="img" aria-label={`Structure ${pdbId}`} />
      {msg && <p className="note">{msg}</p>}
    </div>
  );
}
