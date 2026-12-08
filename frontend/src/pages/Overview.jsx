/* Overview screen. Mock data at the top; swap for your /api/stats and /api/activity. */

import React, { useEffect, useState } from "react";
import { Stats, Bar, KV } from "../components/ui.jsx";
import { ProteinArt } from "../components/Art.jsx";
import { fetchBioactivity, fetchStats, fetchTargets } from "../api.js";

const count = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toLocaleString("en-US") : "-";
const score = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toFixed(2) : "-";

function Overview({ onNavigate }) {
  const [stats, setStats] = useState(null);
  const [latest, setLatest] = useState([]);
  const [topTargets, setTopTargets] = useState([]);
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
  const maxActivityCount = Math.max(1, ...topTargets.map((target) => Number(target.activity_count) || 0));
  return (
    <>
      <h1 className="dd-h1">AI-guided drug–target screening</h1>
      <p className="dd-sub">Machine learning and deep learning models rank compounds against a protein target with calibrated confidence and evidence from ChEMBL.</p>
      <div className="dd-head-actions">
        <button type="button" className="dd-btn dd-btn-primary" onClick={() => onNavigate("screening")}>Start screening</button>
        <button type="button" className="dd-btn dd-btn-ghost" onClick={() => onNavigate("bioactivity")}>Browse bioactivity</button>
      </div>

      <Stats items={[
        { value: count(stats?.proteins), label: "Target proteins" },
        { value: count(stats?.compounds), label: "Unique compounds" },
        { value: count(stats?.activities), label: "Bioactivity records" },
        { value: count(stats?.activities_with_pchembl), label: "With pChEMBL" },
      ]} />

      <div className="dd-split">
        <div className="dd-stack">
          <section className="dd-card dd-card-flush">
            <div className="dd-card-head" style={{ padding: "18px 20px 14px" }}>
              <span className="dd-card-title">Latest bioactivity records</span>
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
                        <span className="is-strong">{row.compound_name || row.compound_chembl_id || "—"}</span>
                        <em>{row.compound_chembl_id || "—"}</em>
                      </span>
                    </td>
                    <td className="is-strong">{row.protein_name || row.protein_chembl_id || "—"}</td>
                    <td><span className="dd-chip">{row.standard_type || row.assay_type || "—"}</span></td>
                    <td className="is-num is-strong">{score(row.pchembl_value)}</td>
                  </tr>
                ))}
                {!loading && !error && latest.length === 0 && <tr><td colSpan="4">—</td></tr>}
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
              <div key={target.chembl_id} style={{ display: "grid", gridTemplateColumns: "70px 1fr 62px", alignItems: "center", gap: 14, padding: "8px 0" }}>
                <span style={{ fontSize: 11.5, fontWeight: 600 }}>{target.name || target.chembl_id || "—"}</span>
                <Bar pct={Math.round((Number(target.activity_count) || 0) / maxActivityCount * 100)} />
                <span className="is-num" style={{ fontSize: 11.5, textAlign: "right", color: "var(--dd-mute)" }}>{count(target.activity_count)}</span>
              </div>
            ))}
          </section>
        </div>

        <section className="dd-card">
          <div className="dd-card-head"><span className="dd-card-title">Structure</span></div>
          <ProteinArt seed={4} height={150} />
          <div style={{ marginTop: 14 }}>
            <KV rows={[
              { k: "Target", v: "EGFR" },
              { k: "Resolution", v: "2.6 Å" },
              { k: "Ligand", v: "Erlotinib" },
              { k: "PDB", v: "1M17" },
              { k: "Source", v: "RCSB" },
            ]} />
          </div>
        </section>
      </div>
    </>
  );
}

export default Overview;
