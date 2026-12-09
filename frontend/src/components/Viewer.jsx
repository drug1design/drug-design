import { useEffect, useRef, useState } from "react";

let viewerScriptPromise;

function loadViewerScript() {
  if (window.$3Dmol) return Promise.resolve();
  if (!viewerScriptPromise) {
    viewerScriptPromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://cdnjs.cloudflare.com/ajax/libs/3Dmol/2.4.2/3Dmol-min.js";
      script.onload = () => {
        if (window.$3Dmol) resolve();
        else reject(new Error("The 3D viewer did not initialize."));
      };
      script.onerror = () => {
        viewerScriptPromise = null;
        reject(new Error("Unable to load the 3D viewer."));
      };
      document.head.appendChild(script);
    });
  }
  return viewerScriptPromise;
}

function useViewerScript() {
  const [status, setStatus] = useState(() => window.$3Dmol ? "ready" : "loading");
  useEffect(() => {
    let active = true;
    loadViewerScript().then(
      () => { if (active) setStatus("ready"); },
      () => { if (active) setStatus("error"); },
    );
    return () => { active = false; };
  }, []);
  return status;
}

export default function Viewer({ pdbId, smiles, title = "3D structure", className = "", focusResidue, compact = false }) {
  const ref = useRef(null);
  const viewerStatus = useViewerScript();
  const [msg, setMsg] = useState("Loading 3D viewer...");

  useEffect(() => {
    if (viewerStatus === "loading") {
      setMsg("Loading 3D viewer...");
      return undefined;
    }
    if (viewerStatus === "error") {
      setMsg("Unable to load the 3D viewer. Check your internet connection.");
      return undefined;
    }
    if (!ref.current || !pdbId) return undefined;
    let dead = false;
    ref.current.innerHTML = "";
    // Transparent canvas: the navy gradient behind it comes from CSS (.protein-structure-viewer).
    const v = window.$3Dmol.createViewer(ref.current, { backgroundColor: "0x0b1a33", backgroundAlpha: 0 });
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
    fetch(`https://files.rcsb.org/download/${String(pdbId).trim().toUpperCase()}.pdb`)
      .then((r) => {
        if (!r.ok) throw new Error();
        return r.text();
      })
      .then((t) => {
        if (dead) return;
        v.addModel(t, "pdb");
        // Space-filling blue protein with the bound ligands in orange ball-and-stick.
        // Patches of three close blues (per 8 residues) give the bumpy look of the hero illustration.
        const blues = ["#2f6cf0", "#4a88ff", "#6ea6ff"];
        v.setStyle({}, { sphere: { colorfunc: (atom) => blues[Math.floor(Math.abs(atom.resi || 0) / 8) % 3] } });
        v.setStyle({ resn: "HOH" }, {});
        v.setStyle({ hetflag: true, not: { resn: "HOH" } }, { stick: { colorscheme: "orangeCarbon", radius: 0.3 }, sphere: { colorscheme: "orangeCarbon", scale: 0.3 } });
        if (smiles) {
          const ligand = v.addModel(smiles, "smi");
          ligand.setStyle({}, { stick: { colorscheme: "cyanCarbon", radius: 0.16 } });
        }
        if (focusResidue) v.setStyle({ resn: focusResidue }, { sphere: { colorscheme: "orangeCarbon" } });
        v.zoomTo(focusResidue ? { resn: focusResidue } : {});
        // zoomTo's second argument is an animation time, not a scale: zoom in separately so the
        // protein fills the frame like the hero illustration.
        v.zoom(compact ? 1.7 : 1.25);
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
  }, [viewerStatus, pdbId, smiles, focusResidue, compact]);

  if (!pdbId) return <p className="note">No PDB ID associated with this protein.</p>;

  return (
    <div className={className}>
      <div className="protein-structure-viewer" ref={ref} role="img" aria-label={title} />
      {msg && <p className="note">{msg}</p>}
    </div>
  );
}
