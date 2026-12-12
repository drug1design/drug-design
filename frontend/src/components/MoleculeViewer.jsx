/* Rotatable 3D shape of one compound: an RDKit conformer (ETKDG + MMFF) from the backend,
   drawn with the same 3Dmol library as the protein viewer. Jmol colours (F green, S yellow). */
import { useEffect, useRef, useState } from "react";
import { loadViewerScript } from "./Viewer.jsx";
import { elementName, elementSymbol, elementsPresent } from "../lib/elements.js";

const STYLES = [
  { id: "stick", label: "Sticks", style: { stick: { radius: 0.16, colorscheme: "Jmol" } } },
  { id: "ball", label: "Ball & stick", style: { stick: { radius: 0.12, colorscheme: "Jmol" }, sphere: { scale: 0.28, colorscheme: "Jmol" } } },
  { id: "sphere", label: "Space-filling", style: { sphere: { colorscheme: "Jmol" } } },
];

/* One label per atom that is not carbon or hydrogen, with the element's full name (N -> Nitrogen,
   Na -> Sodium), so the parts of the molecule that can form interactions are named on the model. */
function addElementLabels(v) {
  return v.selectedAtoms({}).filter((a) => !["C", "H"].includes(elementSymbol(a.elem))).map((a) => v.addLabel(elementName(a.elem), {
    position: { x: a.x, y: a.y, z: a.z },
    fontSize: 11,
    fontColor: "white",
    backgroundColor: "#0b1a33",
    backgroundOpacity: 0.75,
    borderThickness: 0,
    inFront: true,
    alignment: "center",
  }));
}

export default function MoleculeViewer({ url, title = "3D structure", className = "" }) {
  const ref = useRef(null);
  const viewerRef = useRef(null);
  const [msg, setMsg] = useState("Loading 3D shape...");
  const [styleId, setStyleId] = useState("ball");
  const [showLabels, setShowLabels] = useState(true);
  const [elements, setElements] = useState([]);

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
        setElements(elementsPresent(v.selectedAtoms({})));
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

  useEffect(() => {
    const v = viewerRef.current;
    if (!v || !showLabels) return undefined;
    const labels = addElementLabels(v);
    v.render();
    return () => { labels.forEach((l) => v.removeLabel(l)); v.render(); };
  }, [showLabels, elements]);

  return (
    <div className={`dd-viewer ${className}`.trim()}>
      <div className="protein-structure-viewer" ref={ref} role="img" aria-label={title} />
      {!msg && (
        <div className="dd-viewer-modes" role="group" aria-label="3D style">
          {STYLES.map((s) => (
            <button key={s.id} type="button" aria-pressed={styleId === s.id} className={styleId === s.id ? "is-on" : ""} onClick={() => setStyleId(s.id)}>{s.label}</button>
          ))}
          <button type="button" aria-pressed={showLabels} className={showLabels ? "is-on" : ""} onClick={() => setShowLabels(!showLabels)}>Atom names</button>
        </div>
      )}
      {!msg && elements.length > 0 && (
        <ul className="dd-viewer-legend" aria-label="Elements in this molecule">
          {elements.map((e) => (
            <li key={e.symbol}><i style={{ background: e.color }} aria-hidden="true" />{e.name} ({e.symbol}) × {e.count}</li>
          ))}
        </ul>
      )}
      {msg && <p className="note">{msg}</p>}
    </div>
  );
}
