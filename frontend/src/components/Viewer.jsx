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

/* The three ways a structure can be shown when the page asks for a choice (`modes`). */
const VIEW_MODES = [
  { id: "ribbon", label: "Ribbons" },
  { id: "atoms", label: "Atoms" },
  { id: "binding", label: "Binding" },
];

const RIBBON_COLOR = "#6f9bff";
const LIGAND_STICKS = { stick: { colorscheme: "orangeCarbon", radius: 0.22 } };
const LIGAND_BALLS = { stick: { colorscheme: "orangeCarbon", radius: 0.25 }, sphere: { colorscheme: "orangeCarbon", scale: 0.3 } };
/* Element colours for the space-filling view: light-blue carbon, red oxygen, blue nitrogen. */
const ATOM_COLORS = { prop: "elem", map: { C: "#8fb3ff", O: "#ff6b6b", N: "#4f7dff", S: "#ffd166", P: "#ffa94d", H: "#ffffff" } };
const NOT_WATER = { hetflag: true, not: { resn: "HOH" } };

/* Common non-drug HETATM groups: glycosylation sugars and crystallisation additives/buffers. */
const NOT_A_LIGAND = new Set([
  "NAG", "NDG", "MAN", "BMA", "FUC", "GAL", "GLC", "BGC", "SIA", "FUL",
  "SO4", "PO4", "GOL", "EDO", "PEG", "PG4", "PGE", "1PE", "P6G", "ACT", "DMS", "MPD", "TRS",
  "EPE", "MES", "CIT", "FMT", "IMD", "BME", "DTT", "MLI", "TAR", "ACY", "IPA", "PE4",
]);

/* The bound small molecule of a PDB entry: the largest HETATM residue with at least six atoms
   that is not water, a sugar or a crystallisation additive. Null when there is none. */
function findLigand(model) {
  const groups = new Map();
  model.selectedAtoms(NOT_WATER).forEach((atom) => {
    if (NOT_A_LIGAND.has(atom.resn)) return;
    const key = `${atom.chain}|${atom.resi}|${atom.resn}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(atom);
  });
  let best = null;
  groups.forEach((atoms) => { if (atoms.length >= 6 && (!best || atoms.length > best.length)) best = atoms; });
  if (!best) return null;
  const { chain, resi, resn } = best[0];
  return { chain, resi, resn, atoms: best };
}

const centroid = (atoms) => {
  const c = atoms.reduce((s, a) => ({ x: s.x + a.x, y: s.y + a.y, z: s.z + a.z }), { x: 0, y: 0, z: 0 });
  return { x: c.x / atoms.length, y: c.y / atoms.length, z: c.z / atoms.length };
};

/* HETATM lines of one residue, read straight from the downloaded PDB text. */
function ligandPdbLines(pdbText, { chain, resi, resn }) {
  return pdbText.split("\n").filter((line) => line.startsWith("HETATM")
    && line.slice(17, 20).trim() === resn
    && line.slice(21, 22).trim() === String(chain || "").trim()
    && Number(line.slice(22, 26)) === Number(resi));
}

/* Applies one view mode to an already loaded structure. Returns a cleanup function. */
function applyMode(scene, mode, { compact, focusResidue }, setCaption) {
  const { v, model, pdbText } = scene;
  const frames = { raf: 0, timer: 0 };
  let ligandModel = null;
  setCaption("");
  model.setStyle({}, {});

  const ribbon = () => {
    model.setStyle({}, { cartoon: { color: compact ? RIBBON_COLOR : "spectrum", opacity: 0.9 } });
    model.setStyle(NOT_WATER, LIGAND_STICKS);
    if (focusResidue) model.setStyle({ resn: focusResidue }, { stick: { colorscheme: "whiteCarbon", radius: 0.25 } });
    v.zoomTo(focusResidue ? { resn: focusResidue } : {}, compact ? 1.25 : 0.78);
  };

  if (mode === "atoms") {
    model.setStyle({}, { sphere: { colorscheme: ATOM_COLORS } });
    model.setStyle({ resn: "HOH" }, {});
    model.setStyle(NOT_WATER, { sphere: { colorscheme: "orangeCarbon" } });
    v.zoomTo({});
  } else if (mode === "binding") {
    const ligand = findLigand(model);
    const lines = ligand ? ligandPdbLines(pdbText, ligand) : [];
    if (!ligand || !lines.length) {
      ribbon();
      setCaption("This PDB entry has no bound small molecule to show.");
    } else {
      // Faded ribbons, the pocket residues (within 5 Å of the ligand) as sticks, and the ligand
      // itself as a separate model so only it is redrawn while it moves.
      model.setStyle({}, { cartoon: { color: RIBBON_COLOR, opacity: 0.5 } });
      model.setStyle({ hetflag: true }, {});
      const protein = model.selectedAtoms({ hetflag: false });
      const pocket = new Set();
      protein.forEach((atom) => {
        if (ligand.atoms.some((l) => (l.x - atom.x) ** 2 + (l.y - atom.y) ** 2 + (l.z - atom.z) ** 2 < 25)) pocket.add(`${atom.chain}|${atom.resi}`);
      });
      pocket.forEach((key) => {
        const [chain, resi] = key.split("|");
        model.setStyle({ chain, resi: Number(resi), hetflag: false }, { cartoon: { color: RIBBON_COLOR, opacity: 0.5 }, stick: { colorscheme: "cyanCarbon", radius: 0.14 } });
      });

      ligandModel = v.addModel(lines.join("\n"), "pdb");
      ligandModel.setStyle({}, LIGAND_BALLS);
      const ligandAtoms = ligandModel.selectedAtoms({});
      const finalPose = ligandAtoms.map((a) => ({ x: a.x, y: a.y, z: a.z }));

      // The molecule starts 18 Å outside its site, on the side facing away from the protein's
      // centre, and glides into its measured pose. The path is kept in the screen plane (the
      // camera is not rotated yet), so the motion is visible instead of running toward the viewer.
      const site = centroid(ligandAtoms);
      const core = centroid(protein.length ? protein : ligandAtoms);
      let d = { x: site.x - core.x, y: site.y - core.y, z: 0 };
      const len = Math.hypot(d.x, d.y);
      d = len < 0.5 ? { x: 1, y: 0, z: 0 } : { x: d.x / len, y: d.y / len, z: 0 };
      const away = compact ? 12 : 16;

      const place = (k) => {
        ligandAtoms.forEach((a, i) => {
          a.x = finalPose[i].x + d.x * away * k;
          a.y = finalPose[i].y + d.y * away * k;
          a.z = finalPose[i].z + d.z * away * k;
        });
        ligandModel.setStyle({}, LIGAND_BALLS);
        v.render();
      };

      v.zoomTo({ model: ligandModel });
      v.zoom(compact ? 0.4 : 0.25); // pull back so the pocket and the approach path both show
      setCaption(compact
        ? `Illustrative path · ${ligand.resn} pose from PDB`
        : `Illustrative approach path; the final pose of ${ligand.resn} is the measured PDB pose.`);

      const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      if (reduceMotion) {
        place(0);
      } else {
        const glide = 2600;
        const hold = 1600;
        const run = () => {
          const start = performance.now();
          const step = (now) => {
            const t = Math.min(1, (now - start) / glide);
            place((1 - t) ** 3); // ease-out: fast at first, settling gently into the pocket
            if (t < 1) frames.raf = window.requestAnimationFrame(step);
            else frames.timer = window.setTimeout(run, hold);
          };
          frames.raf = window.requestAnimationFrame(step);
        };
        place(1); // start outside straight away, not in the final pose
        run();
      }
    }
  } else {
    ribbon();
  }
  v.render();

  return () => {
    window.cancelAnimationFrame(frames.raf);
    window.clearTimeout(frames.timer);
    if (ligandModel) {
      v.removeModel(ligandModel);
      v.render();
    }
  };
}

export default function Viewer({ pdbId, smiles, title = "3D structure", className = "", focusResidue, compact = false, modes = false }) {
  const ref = useRef(null);
  const sceneRef = useRef(null);
  const viewerStatus = useViewerScript();
  const [msg, setMsg] = useState("Loading 3D viewer...");
  const [mode, setMode] = useState("ribbon");
  const [loadedCount, setLoadedCount] = useState(0);
  const [caption, setCaption] = useState("");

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
    sceneRef.current = null;
    const v = window.$3Dmol.createViewer(ref.current, { backgroundColor: "0x0b1a33" });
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
        const model = v.addModel(t, "pdb");
        if (smiles) {
          const ligand = v.addModel(smiles, "smi");
          ligand.setStyle({}, { stick: { colorscheme: "cyanCarbon", radius: 0.16 } });
        }
        // Styling is applied by the view-mode effect below, so switching modes never refetches.
        sceneRef.current = { v, model, pdbText: t };
        setLoadedCount((n) => n + 1);
        window.requestAnimationFrame(() => {
          v.resize();
          v.render();
        });
        setMsg("");
      })
      .catch(() => !dead && setMsg("Failed to load structure from PDB."));
    return () => {
      dead = true;
      sceneRef.current = null;
      if (observer) observer.disconnect();
    };
  }, [viewerStatus, pdbId, smiles, focusResidue, compact]);

  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene) return undefined;
    return applyMode(scene, mode, { compact, focusResidue }, setCaption);
  }, [loadedCount, mode, compact, focusResidue]);

  if (!pdbId) return <p className="note">No PDB ID associated with this protein.</p>;

  return (
    <div className={`dd-viewer ${className}`.trim()}>
      <div className="protein-structure-viewer" ref={ref} role="img" aria-label={title} />
      {modes && (
        <div className="dd-viewer-modes" role="group" aria-label="Structure view">
          {VIEW_MODES.map((m) => (
            <button key={m.id} type="button" aria-pressed={mode === m.id} className={mode === m.id ? "is-on" : ""} onClick={() => setMode(m.id)}>
              {m.label}
            </button>
          ))}
        </div>
      )}
      {modes && caption && <p className="dd-viewer-caption">{caption}</p>}
      {msg && <p className="note">{msg}</p>}
    </div>
  );
}
