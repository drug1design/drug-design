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
const PARTNER_STYLE = { cartoon: { color: "#ffa94d" }, stick: { colorscheme: "orangeCarbon", radius: 0.1 } };
const NOT_WATER = { hetflag: true, not: { resn: "HOH" } };

/* Atoms view: every residue coloured by its chemical class, so charged patches, polar surface
   and hydrophobic regions read at a glance. Shown with a legend (RESIDUE_CLASSES). */
const RESIDUE_CLASSES = [
  { label: "Hydrophobic", color: "#c3cee0", resn: ["ALA", "VAL", "LEU", "ILE", "MET", "PHE", "TRP", "PRO", "GLY", "CYS"] },
  { label: "Polar", color: "#5fd3a0", resn: ["SER", "THR", "ASN", "GLN", "TYR"] },
  { label: "Positive (+)", color: "#5b8cff", resn: ["LYS", "ARG", "HIS"] },
  { label: "Negative (−)", color: "#ff6b6b", resn: ["ASP", "GLU"] },
  { label: "Bound molecule", color: "#ffa94d", resn: [] },
];
const CLASS_COLOR = {};
RESIDUE_CLASSES.forEach((c) => c.resn.forEach((r) => { CLASS_COLOR[r] = c.color; }));

/* Common non-drug HETATM groups: glycosylation sugars and crystallisation additives/buffers. */
const NOT_A_LIGAND = new Set([
  "NAG", "NDG", "MAN", "BMA", "FUC", "GAL", "GLC", "BGC", "SIA", "FUL",
  "SO4", "PO4", "GOL", "EDO", "PEG", "PG4", "PGE", "1PE", "P6G", "ACT", "DMS", "MPD", "TRS",
  "EPE", "MES", "CIT", "FMT", "IMD", "BME", "DTT", "MLI", "TAR", "ACY", "IPA", "PE4",
]);

const titleCase = (s) => s.toLowerCase().replace(/\b[a-z]/g, (ch) => ch.toUpperCase());

/* Molecule name for each chain, from the COMPND records of the PDB file. */
function chainNames(pdbText) {
  const names = {};
  let current = "";
  pdbText.split("\n").forEach((line) => {
    if (!line.startsWith("COMPND")) return;
    const text = line.slice(10).trim();
    const molecule = text.match(/^MOLECULE:\s*(.+?);?\s*$/);
    if (molecule) current = titleCase(molecule[1]);
    const chains = text.match(/^CHAIN:\s*(.+?);?\s*$/);
    if (chains && current) chains[1].split(",").forEach((c) => { names[c.trim()] = current; });
  });
  return names;
}

const near = (a, b, r2) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2 < r2;

/* What the Binding view animates, from the structure's own content:
   1. the largest bound small molecule (not water, a sugar or an additive), or else
   2. a smaller protein partner chain that touches a larger chain (e.g. EGF on its receptor).
   Null when the entry holds neither, such as an apo structure. */
function findBinder(model, pdbText) {
  const groups = new Map();
  model.selectedAtoms(NOT_WATER).forEach((atom) => {
    if (NOT_A_LIGAND.has(atom.resn)) return;
    const key = `${atom.chain}|${atom.resi}|${atom.resn}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(atom);
  });
  let best = null;
  groups.forEach((atoms) => { if (atoms.length >= 6 && (!best || atoms.length > best.length)) best = atoms; });
  if (best) {
    const { chain, resi, resn } = best[0];
    const lines = pdbText.split("\n").filter((line) => line.startsWith("HETATM")
      && line.slice(17, 20).trim() === resn
      && line.slice(21, 22).trim() === String(chain || "").trim()
      && Number(line.slice(22, 26)) === Number(resi));
    if (lines.length) return { kind: "small", atoms: best, lines, hide: { hetflag: true }, name: resn, short: resn };
  }

  const byChain = new Map();
  model.selectedAtoms({ hetflag: false }).forEach((atom) => {
    if (!byChain.has(atom.chain)) byChain.set(atom.chain, []);
    byChain.get(atom.chain).push(atom);
  });
  const largest = Math.max(0, ...[...byChain.values()].map((a) => a.length));
  const partners = [...byChain.entries()]
    .filter(([, atoms]) => atoms.length >= 50 && atoms.length < largest * 0.4)
    .sort((x, y) => x[1].length - y[1].length);
  for (const [chain, atoms] of partners) {
    const hosts = [...byChain.entries()].filter(([c, a]) => c !== chain && a.length >= largest * 0.4).flatMap(([, a]) => a);
    if (atoms.some((p) => hosts.some((h) => near(p, h, 20)))) {
      const lines = pdbText.split("\n").filter((line) => line.startsWith("ATOM") && line.slice(21, 22) === chain);
      const molecule = chainNames(pdbText)[chain] || "Partner protein";
      return { kind: "chain", atoms, lines, hide: { chain }, name: `${molecule} (chain ${chain})`, short: molecule };
    }
  }
  return null;
}

const centroid = (atoms) => {
  const c = atoms.reduce((s, a) => ({ x: s.x + a.x, y: s.y + a.y, z: s.z + a.z }), { x: 0, y: 0, z: 0 });
  return { x: c.x / atoms.length, y: c.y / atoms.length, z: c.z / atoms.length };
};

/* Applies one view mode to an already loaded structure. Returns a cleanup function. */
function applyMode(scene, mode, { compact, focusResidue }, setCaption) {
  const { v, model, pdbText } = scene;
  const frames = { raf: 0, timer: 0 };
  let binderModel = null;
  setCaption("");
  model.setStyle({}, {});

  const ribbon = () => {
    model.setStyle({}, { cartoon: { color: compact ? RIBBON_COLOR : "spectrum", opacity: 0.9 } });
    model.setStyle(NOT_WATER, LIGAND_STICKS);
    if (focusResidue) model.setStyle({ resn: focusResidue }, { stick: { colorscheme: "whiteCarbon", radius: 0.25 } });
    v.zoomTo(focusResidue ? { resn: focusResidue } : {}, compact ? 1.25 : 0.78);
  };

  if (mode === "atoms") {
    model.setStyle({}, { sphere: { colorfunc: (atom) => CLASS_COLOR[atom.resn] || RESIDUE_CLASSES[0].color } });
    model.setStyle({ resn: "HOH" }, {});
    model.setStyle(NOT_WATER, { sphere: { color: RESIDUE_CLASSES[4].color } });
    v.zoomTo({});
  } else if (mode === "binding") {
    const binder = findBinder(model, pdbText);
    if (!binder) {
      ribbon();
      setCaption(compact
        ? "No bound molecule in this PDB entry"
        : "This PDB entry is an unbound (apo) structure: it holds no bound molecule or partner protein to show.");
    } else {
      // Faded ribbons, the contact residues (within 5 Å of the binder) as sticks, and the binder
      // itself as a separate model so only it is redrawn while it moves.
      model.setStyle({}, { cartoon: { color: RIBBON_COLOR, opacity: 0.5 } });
      model.setStyle({ hetflag: true }, {});
      model.setStyle(binder.hide, {});
      const host = model.selectedAtoms({ hetflag: false }).filter((a) => binder.kind !== "chain" || a.chain !== binder.hide.chain);
      const contacts = new Set();
      host.forEach((atom) => { if (binder.atoms.some((b) => near(b, atom, 25))) contacts.add(`${atom.chain}|${atom.resi}`); });
      contacts.forEach((key) => {
        const [chain, resi] = key.split("|");
        model.setStyle({ chain, resi: Number(resi), hetflag: false }, { cartoon: { color: RIBBON_COLOR, opacity: 0.5 }, stick: { colorscheme: "cyanCarbon", radius: 0.14 } });
      });

      const binderStyle = binder.kind === "chain" ? PARTNER_STYLE : LIGAND_BALLS;
      binderModel = v.addModel(binder.lines.join("\n"), "pdb");
      binderModel.setStyle({}, binderStyle);
      const binderAtoms = binderModel.selectedAtoms({});
      const finalPose = binderAtoms.map((a) => ({ x: a.x, y: a.y, z: a.z }));

      // The binder starts outside its site, on the side facing away from the host's centre, and
      // glides into its measured pose. The path is kept in the screen plane (the camera is not
      // rotated yet), so the motion is visible instead of running toward the viewer.
      const site = centroid(binderAtoms);
      const core = centroid(host.length ? host : binderAtoms);
      let d = { x: site.x - core.x, y: site.y - core.y, z: 0 };
      const len = Math.hypot(d.x, d.y);
      d = len < 0.5 ? { x: 1, y: 0, z: 0 } : { x: d.x / len, y: d.y / len, z: 0 };
      const away = binder.kind === "chain" ? (compact ? 20 : 26) : (compact ? 12 : 16);

      const place = (k) => {
        binderAtoms.forEach((a, i) => {
          a.x = finalPose[i].x + d.x * away * k;
          a.y = finalPose[i].y + d.y * away * k;
          a.z = finalPose[i].z + d.z * away * k;
        });
        binderModel.setStyle({}, binderStyle);
        v.render();
      };

      v.zoomTo({ model: binderModel });
      // Pull back so the site and the approach path both show.
      v.zoom(binder.kind === "chain" ? (compact ? 0.6 : 0.5) : (compact ? 0.4 : 0.25));
      setCaption(compact
        ? `Illustrative path · ${binder.short} pose from PDB`
        : `Illustrative approach path; the final pose of ${binder.name} is the measured PDB pose.`);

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
            place((1 - t) ** 3); // ease-out: fast at first, settling gently into the site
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
    if (binderModel) {
      v.removeModel(binderModel);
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
      {modes && mode === "atoms" && !msg && (
        <ul className="dd-viewer-legend" aria-label="Atom colours">
          {RESIDUE_CLASSES.map((c) => (
            <li key={c.label}><i style={{ background: c.color }} aria-hidden="true" />{c.label}</li>
          ))}
        </ul>
      )}
      {msg && <p className="note">{msg}</p>}
    </div>
  );
}
