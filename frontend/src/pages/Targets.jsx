/* Targets screen. Mock index; swap for GET /api/targets. */

import React, { useEffect, useState } from "react";
import { Bar } from "../components/ui.jsx";
import { ProteinArt } from "../components/Art.jsx";
import { IconChevron, IconSearch } from "../components/Icons.jsx";
import { fetchTargets } from "../api.js";

const count = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toLocaleString("en-US") : "-";

function Targets() {
  const [targets, setTargets] = useState([]);
  const [targetCount, setTargetCount] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const first = await fetchTargets({ limit: 100, offset: 0 });
        const all = [...(first?.items || [])];
        for (let offset = 100; offset < (first?.total || 0); offset += 100) {
          const next = await fetchTargets({ limit: 100, offset });
          all.push(...(next?.items || []));
        }
        if (active) { setTargets(all); setTargetCount(first?.total ?? all.length); }
      } catch (err) { if (active) setError(err.message || "Unable to load targets."); }
      finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, []);
  const targetFilters = [
    { label: "All", count: count(targetCount), on: true },
    { label: "Kinase", count: "-" }, { label: "Protease", count: "-" },
    { label: "GPCR", count: "-" }, { label: "Nuclear receptor", count: "-" },
    { label: "Other", count: "-" },
  ];
  const maxActivityCount = Math.max(1, ...targets.map((target) => Number(target.activity_count) || 0));
  const targetNames = {
    CHEMBL203: "EGFR",
    CHEMBL1075104: "LRRK2",
    CHEMBL1075189: "PKM",
    CHEMBL1075138: "TDP1",
  };
  return (
    <>
      <h1 className="dd-h1">Targets in the index</h1>
      <p className="dd-sub">{count(targetCount)} protein targets with a solved structure, a defined binding site and measured bioactivity in ChEMBL 37.</p>

      <div className="dd-row-between" style={{ marginTop: 20, flexWrap: "wrap", gap: 12 }}>
        <div className="dd-pills" style={{ marginTop: 0 }}>
          {targetFilters.map((f) => (
            <button type="button" key={f.label} className={"dd-pill" + (f.on ? " is-on" : "")}>
              {f.label} <em>{f.count}</em>
            </button>
          ))}
        </div>
        <label className="dd-search">
          <IconSearch />
          <input placeholder="Search target, gene or UniProt" />
        </label>
      </div>

      <div className="dd-grid-3 dd-mt16">
                {loading && <div className="dd-card">Loading...</div>}
        {!loading && error && <div className="dd-card">{error}</div>}
        {!loading && !error && targets.slice(0, 6).map((t, i) => (
          <article className="dd-target" key={t.chembl_id}>
            <ProteinArt seed={i + 2} height={104} />
            <div className="dd-target-body">
              <div className="dd-target-top"><b>{targetNames[t.chembl_id] || t.name || t.chembl_id || "-"}</b><IconChevron /></div>
              <div className="dd-target-desc">{t.organism || t.target_type || "-"}</div>
              <div className="dd-target-meta">{t.uniprot_id || "-"} / {t.target_type || "-"} / {t.pdb_id || "-"}</div>
              <div className="dd-target-counts">
                <div><b>{count(t.activity_count)}</b><span>records</span></div>
                <div><b>-</b><span>compounds</span></div>
              </div>
              <Bar pct={Math.round((Number(t.activity_count) || 0) / maxActivityCount * 100)} />
            </div>
          </article>
        ))}
      </div>
      <p className="dd-tiny" style={{ textAlign: "right", marginTop: 12 }}>
        Structure thumbnails are projected from each card's PDB entry. Record and compound counts are illustrative.
      </p>
    </>
  );
}

export default Targets;
