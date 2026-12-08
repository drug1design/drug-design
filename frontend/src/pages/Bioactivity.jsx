/* Bioactivity screen. Mock records; swap for GET /api/bioactivity. */

import React, { useEffect, useState } from "react";
import { Stats } from "../components/ui.jsx";
import { IconSearch } from "../components/Icons.jsx";
import { fetchBioactivity, fetchStats } from "../api.js";

const ASSAY_FILTERS = [
  { label: "All", on: true }, { label: "IC50" }, { label: "Ki" }, { label: "Kd" }, { label: "EC50" }, { label: "% inhibition" },
];

function Bioactivity() {
  const [stats, setStats] = useState(null);
  const [records, setRecords] = useState([]);
  const [total, setTotal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    Promise.all([fetchStats(), fetchBioactivity({ limit: 9 })])
      .then(([nextStats, page]) => {
        if (!active) return;
        setStats(nextStats); setRecords(page?.items || []); setTotal(page?.total ?? null);
      })
      .catch((err) => { if (active) setError(err.message || "Unable to load bioactivity."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const fmtCount = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toLocaleString("en-US") : "-";
  const fmtScore = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toFixed(2) : "-";
  const formatValue = (row) => row.standard_value == null ? "-" : `${row.standard_value}${row.standard_units ? ` ${row.standard_units}` : ""}`;
  return (
    <>
      <h1 className="dd-h1">Bioactivity records</h1>
      <p className="dd-sub">{fmtCount(stats?.activities)} measured activities across {fmtCount(stats?.proteins)} targets and {fmtCount(stats?.compounds)} compounds, curated from ChEMBL 37.</p>

      <Stats items={[
        { value: fmtCount(stats?.activities), label: "Measured records" },
        { value: fmtCount(stats?.activities_with_pchembl), label: "With pChEMBL" },
        { value: fmtCount(stats?.assay_types?.length), label: "Assays" },
        { value: "-", label: "Source documents" },
      ]} />

      <div className="dd-row-between" style={{ marginTop: 20, flexWrap: "wrap", gap: 12 }}>
        <div className="dd-pills" style={{ marginTop: 0 }}>
          {ASSAY_FILTERS.map((f) => (
            <button type="button" key={f.label} className={"dd-pill" + (f.on ? " is-on" : "")}>{f.label}</button>
          ))}
          <span className="dd-tiny" style={{ marginLeft: 6 }}>pChEMBL ≥ 5 · single-protein targets</span>
        </div>
        <label className="dd-search">
          <IconSearch />
          <input placeholder="Search compound or target" />
        </label>
      </div>

      <section className="dd-card dd-card-flush dd-mt16">
        <div className="dd-card-head" style={{ padding: "18px 20px 12px" }}>
          <span className="dd-card-title">Records</span>
          <button type="button" className="dd-link">{fmtCount(total)} rows · Export CSV →</button>
        </div>
        <table className="dd-table">
          <thead>
            <tr>
              <th>Compound</th><th>Target</th><th>Assay</th><th className="is-num">Value</th>
              <th className="is-num">pChEMBL</th><th>Source</th><th className="is-num">Year</th>
            </tr>
          </thead>
          <tbody>
            {loading ? <tr><td colSpan="7">Loading...</td></tr> : error ? <tr><td colSpan="7">{error}</td></tr> : records.length ? records.map((r, i) => (
              <tr key={`${r.id}-${i}`}>
                <td><span className="dd-cell-name"><span className="is-strong">{r.compound_chembl_id || "-"}</span><em>{r.compound_name || "-"}</em></span></td>
                <td className="is-strong">{r.protein_name || r.protein_chembl_id || "-"}</td><td>{r.standard_type || r.assay_type || "-"}</td>
                <td className="is-num">{formatValue(r)}</td><td className="is-num" style={{ color: "var(--dd-brand)", fontWeight: 700 }}>{fmtScore(r.pchembl_value)}</td>
                <td style={{ color: "var(--dd-mute)" }}>{r.document_journal || r.assay_chembl_id || "-"}</td><td className="is-num" style={{ color: "var(--dd-mute)" }}>{r.document_year ?? "-"}</td>
              </tr>
            )) : <tr><td colSpan="7">-</td></tr>}
          </tbody>
        </table>
        <div className="dd-table-foot">
          <span>Showing {fmtCount(records.length)} of {fmtCount(total)} · sorted by pChEMBL</span>
          <span>Page 1 of {total ? Math.ceil(total / 9).toLocaleString("en-US") : "-"}</span>
        </div>
      </section>
    </>
  );
}

export default Bioactivity;
