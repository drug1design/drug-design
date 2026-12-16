/* Small 3D picture of a compound for tables: the RDKit conformer drawn ball-and-stick by 3Dmol in
   one shared, off-screen viewer and kept as an image. One WebGL context serves the whole table,
   so a page of rows never runs into the browser's limit on live 3D canvases. */
import { useEffect, useRef, useState } from "react";
import { loadViewerScript } from "./Viewer.jsx";
import { useNearScreen } from "./LazyMount.jsx";

const WIDTH = 240;
const HEIGHT = 180;
const cache = new Map(); // url -> Promise<dataURL>
let shared = null;
let queue = Promise.resolve();

function sharedViewer() {
  if (shared) return shared;
  const host = document.createElement("div");
  host.setAttribute("aria-hidden", "true");
  Object.assign(host.style, { position: "fixed", left: "-10000px", top: "0", width: `${WIDTH}px`, height: `${HEIGHT}px`, pointerEvents: "none" });
  document.body.appendChild(host);
  shared = window.$3Dmol.createViewer(host, { backgroundColor: "0x0b1a33", antialias: true });
  return shared;
}

function renderThumb(url) {
  if (!cache.has(url)) {
    const job = Promise.all([loadViewerScript(), fetch(url).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.text(); })])
      .then(([, sdf]) => {
        // Draw one molecule at a time in the shared viewer.
        const run = queue.then(() => {
          const v = sharedViewer();
          v.clear();
          v.addModel(sdf, "sdf");
          v.setStyle({}, { stick: { radius: 0.14, colorscheme: "Jmol" }, sphere: { scale: 0.26, colorscheme: "Jmol" } });
          v.setStyle({ elem: "H" }, { stick: { radius: 0.08, colorscheme: "Jmol" } });
          v.zoomTo();
          v.rotate(25, { x: 1, y: 0.4, z: 0 });
          v.zoom(1.1);
          v.render();
          return v.pngURI();
        });
        queue = run.catch(() => {});
        return run;
      });
    job.catch(() => cache.delete(url));
    cache.set(url, job);
  }
  return cache.get(url);
}

export default function Molecule3DThumb({ url, alt, fallback = null }) {
  const [state, setState] = useState({ src: null, failed: false });
  // Only rows on or near the screen ask the server for their 3D shape, so a 300-row page
  // spreads its requests out as the person scrolls instead of sending them all at once.
  const box = useRef(null);
  const near = useNearScreen(box, { rootMargin: "400px", once: true });
  useEffect(() => {
    if (!near) return undefined;
    let active = true;
    setState({ src: null, failed: false });
    renderThumb(url).then(
      (src) => { if (active) setState({ src, failed: false }); },
      () => { if (active) setState({ src: null, failed: true }); },
    );
    return () => { active = false; };
  }, [url, near]);
  if (state.failed) return fallback;
  return (
    <span className="dd-thumb3d" ref={box}>
      {state.src ? <img src={state.src} alt={alt} width="120" height="90" /> : <span className="dd-thumb3d-wait" aria-label="Loading 3D shape" />}
      <span className="dd-thumb3d-badge" aria-hidden="true">3D</span>
    </span>
  );
}
