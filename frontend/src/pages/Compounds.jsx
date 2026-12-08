/* Compounds screen. Mock rows; swap for GET /api/compounds. */

import React, { useEffect, useState } from "react";
import { Stats, Bar } from "../components/ui.jsx";
import { fetchCompound, fetchCompounds, fetchStats } from "../api.js";

const formatCount = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toLocaleString("en-US") : "-";
const formatNumber = (value, digits = 1) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : "-";

function Compounds() {
  const [stats, setStats] = useState(null);
  const [compounds, setCompounds] = useState([]);
  const [total, setTotal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const [nextStats, page] = await Promise.all([fetchStats(), fetchCompounds({ limit: 10, offset: 0 })]);
        const details = await Promise.all((page?.items || []).map((item) => fetchCompound(item.chembl_id).catch(() => item)));
        if (active) { setStats(nextStats); setCompounds(details); setTotal(page?.total ?? null); }
      } catch (err) { if (active) setError(err.message || "Unable to load compounds."); }
      finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, []);
  const rows = compounds.map((item) => ({
    name: item.name || "-", id: item.chembl_id || "-", mw: formatNumber(item.molecular_weight),
    logp: formatNumber(item.logp ?? item.alogp), hbd: formatCount(item.hbd ?? item.lipinski?.hbd), hba: formatCount(item.hba ?? item.lipinski?.hba),
    tpsa: formatNumber(item.tpsa), rotb: formatCount(item.rotatable_bonds), qed: formatNumber(item.qed, 2), qpct: item.qed ? Math.round(item.qed * 100) : 0,
    p: "-", tg: "-",
  }));
  const median = (values) => {
    const sorted = values.map(Number).filter(Number.isFinite).sort((a, b) => a - b);
    if (!sorted.length) return "-";
    const middle = Math.floor(sorted.length / 2);
    return sorted.length % 2 ? sorted[middle].toFixed(1) : ((sorted[middle - 1] + sorted[middle]) / 2).toFixed(1);
  };
  return (
    <>
      <h1 className="dd-h1">Compound set</h1>
      <p className="dd-sub">{formatCount(stats?.compounds)} unique compounds from ChEMBL 37, with the descriptors that drive screening and drug-likeness.</p>

      <Stats items={[
        { value: formatCount(stats?.compounds), label: "Unique compounds" },
        { value: formatCount(stats?.activities_with_pchembl), label: "Measured pChEMBL records" },
        { value: median(compounds.map((item) => item.molecular_weight)), label: "Median molecular weight" },
        { value: median(compounds.map((item) => item.logp ?? item.alogp)), label: "Median cLogP" },
      ]} />

      <section className="dd-card dd-card-flush dd-mt16">
        <div className="dd-card-head" style={{ padding: "18px 20px 12px" }}>
          <span className="dd-card-title">Compounds</span>
          <button type="button" className="dd-link">{formatCount(total)} rows · Export CSV →</button>
        </div>
        <table className="dd-table">
          <thead>
            <tr>
              <th>Compound</th><th className="is-num">MW</th><th className="is-num">cLogP</th>
              <th className="is-num">HBD</th><th className="is-num">HBA</th><th className="is-num">TPSA</th>
              <th className="is-num">ROTB</th><th>QED</th><th className="is-num">Max pChEMBL</th><th className="is-num">Targets</th>
            </tr>
          </thead>
          <tbody>
            {loading ? <tr><td colSpan="10">Loading...</td></tr> : error ? <tr><td colSpan="10">{error}</td></tr> : rows.length ? rows.map((c) => (
              <tr key={c.id}>
                <td><span className="dd-cell-name"><span className="is-strong">{c.name}</span><em>{c.id}</em></span></td>
                <td className="is-num">{c.mw}</td><td className="is-num">{c.logp}</td>
                <td className="is-num">{c.hbd}</td><td className="is-num">{c.hba}</td><td className="is-num">{c.tpsa}</td>
                <td className="is-num">{c.rotb}</td>
                <td><span style={{ display: "flex", alignItems: "center", gap: 8 }}><span style={{ fontVariantNumeric: "tabular-nums" }}>{c.qed}</span><span className="dd-bar dd-bar-sm"><i style={{ width: `${c.qpct}%` }} /></span></span></td>
                <td className="is-num" style={{ color: "var(--dd-brand)", fontWeight: 700 }}>{c.p}</td><td className="is-num">{c.tg}</td>
              </tr>
            )) : <tr><td colSpan="10">-</td></tr>}
          </tbody>
        </table>
        <div className="dd-table-foot">
          <span>Showing {formatCount(compounds.length)} of {formatCount(total)} · sorted by max pChEMBL</span>
          <span>Page 1 of {total ? Math.ceil(total / 10).toLocaleString("en-US") : "-"}</span>
        </div>
      </section>
    </>
  );
}

export default Compounds;
