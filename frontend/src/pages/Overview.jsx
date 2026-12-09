/* Dataset summary, measured activity and live PDB structure metadata. */

import React, { useEffect, useState } from "react";
import { Stats, StatArt, Bar, KV, AssayBadge, Missing, orMissing } from "../components/ui.jsx";
import Viewer from "../components/Viewer.jsx";
import { IconFlask, IconHex, IconPlay, IconPulse } from "../components/Icons.jsx";
import { fetchBioactivity, fetchStats, fetchTargets } from "../api.js";

const count = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toLocaleString("en-US") : "-";
const score = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toFixed(2) : "-";

function Overview({ onNavigate }) {
  const [stats, setStats] = useState(null);
  const [latest, setLatest] = useState([]);
  const [topTargets, setTopTargets] = useState([]);
  const [structureMetadata, setStructureMetadata] = useState(null);
  const [structureLoading, setStructureLoading] = useState(false);
  const [structureError, setStructureError] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    Promise.all([fetchStats(), fetchBioactivity({ limit: 6 }), fetchTargets({ limit: 4 })])
      .then(([nextStats, activities, targets]) => {
        if (!active) return;
        setStats(nextStats);
        setLatest(activities?.items || []);
        setTopTargets(targets?.items || []);
      })
      .catch((err) => { if (active) setError(err.message || "Unable to load data."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const structureTarget = topTargets.find((target) => target.chembl_id === "CHEMBL203" && target.pdb_id)
    || topTargets.find((target) => target.pdb_id)
    || null;
  const structurePdbId = structureTarget?.pdb_id || "";
  useEffect(() => {
    if (!structurePdbId) {
      setStructureMetadata(null);
      setStructureError("");
      setStructureLoading(false);
      return undefined;
    }

    const controller = new AbortController();
    setStructureMetadata(null);
    setStructureError("");
    setStructureLoading(true);
    fetch(`https://data.rcsb.org/rest/v1/core/entry/${encodeURIComponent(structurePdbId)}`, { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`RCSB request failed (${response.status}).`);
        return response.json();
      })
      .then((entry) => {
        if (entry?.entry?.id !== structurePdbId.toUpperCase()) {
          throw new Error(`RCSB returned unexpected structure metadata for ${structurePdbId}.`);
        }
        setStructureMetadata({
          title: entry.struct?.title || "",
          resolution: entry.rcsb_entry_info?.resolution_combined?.[0] ?? null,
        });
      })
      .catch((err) => {
        if (err.name !== "AbortError") setStructureError(err.message || "Unable to load structure metadata from RCSB.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setStructureLoading(false);
      });

    return () => controller.abort();
  }, [structurePdbId]);
  const maxActivityCount = Math.max(1, ...topTargets.map((target) => Number(target.activity_count) || 0));
  return (
    <>
      <section className="dd-hero">
        <img className="dd-hero-img" src="/img/hero-protein.webp" alt="" width="625" height="358" loading="eager" decoding="async" />
        <div className="dd-card dd-hero-copy">
          <h1 className="dd-h1 dd-hero-title">Drug–Target Evidence and Affinity <span className="dd-hero-accent">Analysis</span></h1>
          <p className="dd-sub">Browse measured ChEMBL activity records, inspect protein structures from RCSB PDB, and run the available affinity model with its training limitations shown.</p>
          <div className="dd-head-actions">
            <button type="button" className="dd-btn dd-btn-primary" onClick={() => onNavigate("screening")}><IconPlay /> Start Screening</button>
            <button type="button" className="dd-btn dd-btn-ghost" onClick={() => onNavigate("bioactivity")}><IconPulse /> Browse Bioactivity</button>
          </div>
        </div>
      </section>

      <Stats items={[
        { value: count(stats?.proteins), label: "Target proteins", icon: <StatArt name="protein" />, onOpen: () => onNavigate("targets"), openLabel: "Open target proteins" },
        { value: count(stats?.compounds), label: "Unique compounds", icon: <StatArt name="capsule" />, onOpen: () => onNavigate("compounds"), openLabel: "Open compounds" },
        { value: count(stats?.activities), label: "Bioactivity records", icon: <StatArt name="bars" />, onOpen: () => onNavigate("bioactivity"), openLabel: "Open bioactivity records" },
        { value: count(stats?.activities_with_pchembl), label: "With pChEMBL", icon: <StatArt name="molecule" />, onOpen: () => onNavigate("bioactivity"), openLabel: "Open bioactivity records, sorted by pChEMBL" },
      ]} />

      <div className="dd-split">
        <div className="dd-stack">
          <section className="dd-card dd-card-flush">
            <div className="dd-card-head" style={{ padding: "18px 20px 14px" }}>
              <span className="dd-card-title dd-card-title-icon"><IconFlask /> Latest bioactivity records</span>
              <button type="button" className="dd-link" onClick={() => onNavigate("bioactivity")}>All {count(stats?.activities)} →</button>
            </div>
            <div className="dd-latest-table-wrap">
            <table className="dd-table dd-latest-table">
              <thead>
                <tr><th>Compound</th><th>Target</th><th>Assay</th><th className="is-num">pChEMBL</th></tr>
              </thead>
              <tbody>
                {loading && <tr><td colSpan="4">Loading...</td></tr>}
                {!loading && error && <tr><td colSpan="4">{error}</td></tr>}
                {!loading && !error && latest.map((row) => (
                  <tr key={row.id}>
                    <td>
                      <span className="dd-cell-name">
                        <span className="is-strong">{row.compound_name || row.compound_chembl_id || <Missing />}</span>
                        {row.compound_name && row.compound_chembl_id && <em>{row.compound_chembl_id}</em>}
                      </span>
                    </td>
                    <td className="is-strong">{row.protein_name || row.protein_chembl_id || <Missing />}</td>
                    <td>{row.standard_type ? <AssayBadge type={row.standard_type} /> : row.assay_type ? <span className="dd-chip">{row.assay_type}</span> : <Missing />}</td>
                    <td className="is-num is-strong">{orMissing(score(row.pchembl_value))}</td>
                  </tr>
                ))}
                {!loading && !error && latest.length === 0 && <tr><td colSpan="4">No measured bioactivity records are available.</td></tr>}
              </tbody>
            </table>
            </div>
          </section>

          <section className="dd-card">
            <div className="dd-card-head">
              <span className="dd-card-title">Targets with the most evidence</span>
              <button type="button" className="dd-link" onClick={() => onNavigate("targets")}>All {count(stats?.proteins)} →</button>
            </div>
            {loading && <p className="dd-tiny">Loading...</p>}
            {!loading && error && <p className="dd-tiny">{error}</p>}
            {!loading && !error && topTargets.map((target) => (
              <div key={target.chembl_id} style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.2fr) minmax(0, 1fr) 62px", alignItems: "center", gap: 14, padding: "8px 0" }}>
                <span style={{ fontSize: 11.5, fontWeight: 600 }}>{target.name || target.chembl_id || <Missing />}</span>
                <Bar pct={Math.round((Number(target.activity_count) || 0) / maxActivityCount * 100)} />
                <span className="is-num" style={{ fontSize: 11.5, textAlign: "right", color: "var(--dd-mute)" }}>{count(target.activity_count)}</span>
              </div>
            ))}
          </section>
        </div>

        <section className="dd-card">
          <div className="dd-card-head"><span className="dd-card-title dd-card-title-icon"><IconHex /> Structure</span></div>
          {structureTarget?.pdb_id
            ? <Viewer
                pdbId={structureTarget.pdb_id}
                title={`${structureTarget.name || structureTarget.chembl_id} structure from PDB ${structureTarget.pdb_id}`}
                compact
                className="dd-overview-structure-viewer"
              />
            : <p className="dd-tiny">{loading ? "Loading target structure..." : "No target with a PDB structure is available."}</p>}
          {structureError && <p className="dd-overview-structure-error">{structureError}</p>}
          <div style={{ marginTop: 14 }}>
            <KV rows={[
              { k: "Target", v: structureTarget?.name || structureTarget?.chembl_id || <Missing /> },
              {
                k: "Resolution",
                v: structureLoading ? "Loading..." : structureMetadata?.resolution != null ? `${structureMetadata.resolution} Å` : structureMetadata ? "Not reported" : <Missing />,
              },
              { k: "PDB", v: structureTarget?.pdb_id || <Missing /> },
              {
                k: "Source",
                v: structureTarget?.pdb_id
                  ? <a href={`https://www.rcsb.org/structure/${encodeURIComponent(structureTarget.pdb_id)}`} target="_blank" rel="noreferrer">RCSB PDB ↗</a>
                  : <Missing />,
              },
            ]} />
          </div>
          {structureMetadata?.title && <p className="dd-overview-structure-title">{structureMetadata.title}</p>}
        </section>
      </div>
    </>
  );
}

export default Overview;
