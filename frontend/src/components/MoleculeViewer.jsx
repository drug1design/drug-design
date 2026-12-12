/* Rotatable 3D shape of one compound: an RDKit conformer (ETKDG + MMFF) from the backend,
   drawn with the same 3Dmol library as the protein viewer. Jmol colours (F green, S yellow). */
import { useEffect, useRef, useState } from "react";
import { loadViewerScript } from "./Viewer.jsx";

const STYLES = [
  { id: "stick", label: "Sticks", style: { stick: { radius: 0.16, colorscheme: "Jmol" } } },
  { id: "ball", label: "Ball & stick", style: { stick: { radius: 0.12, colorscheme: "Jmol" }, sphere: { scale: 0.28, colorscheme: "Jmol" } } },
  { id: "sphere", label: "Space-filling", style: { sphere: { colorscheme: "Jmol" } } },
];

export default function MoleculeViewer({ url, title = "3D structure", className = "" }) {
  const ref = useRef(null);
  const viewerRef = useRef(null);
  const [msg, setMsg] = useState("Loading 3D shape...");
  const [styleId, setStyleId] = useState("ball");

  useEffect(() => {
    let dead = false;
    setMsg("Loading 3D shape...");
    Promise.all([loadViewerScript(), fetch(url).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.text(); })])
      .then(([, sdf]) => {
        if (dead || !ref.current) return;
        ref.current.innerHTML = "";
        const v = window.$3Dmol.createViewer(ref.current, { backgroundColor: "0x0b1a33" });
        v.addModel(sdf, "sdf");
        v.setStyle({}, STYLES.find((s) => s.id === "ball").style);
        v.zoomTo();
        v.spin("y", 0.6);
        v.render();
        viewerRef.current = v;
        setMsg("");
      })
      .catch((err) => {
        if (dead) return;
        setMsg(err.message === "404" ? "A 3D shape could not be generated for this compound." : "Unable to load the 3D shape. Check your internet connection.");
      });
    return () => { dead = true; viewerRef.current = null; };
  }, [url]);

  useEffect(() => {
    const v = viewerRef.current;
    if (!v) return;
    v.setStyle({}, STYLES.find((s) => s.id === styleId).style);
    v.render();
  }, [styleId]);

  return (
    <div className={`dd-viewer ${className}`.trim()}>
      <div className="protein-structure-viewer" ref={ref} role="img" aria-label={title} />
      {!msg && (
        <div className="dd-viewer-modes" role="group" aria-label="3D style">
          {STYLES.map((s) => (
            <button key={s.id} type="button" aria-pressed={styleId === s.id} className={styleId === s.id ? "is-on" : ""} onClick={() => setStyleId(s.id)}>{s.label}</button>
          ))}
        </div>
      )}
      {msg && <p className="note">{msg}</p>}
    </div>
  );
}
