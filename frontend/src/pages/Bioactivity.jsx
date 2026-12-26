/* Measured activity records from every source loaded into the deployment. */

import React, { useEffect, useState } from "react";
import { AssayBadge, Missing, orMissing, Stats, StatArt } from "../components/ui.jsx";
import { IconGrid, IconSearch } from "../components/Icons.jsx";
import { fetchBioactivity, fetchStats } from "../api.js";
import { sourceLabel, sourceNote } from "../lib/sources.js";
import { downloadCsv } from "../lib/utils.js";

const PAGE_SIZE = 9;

function Bioactivity() {
  const [stats, setStats] = useState(null);
  const [records, setRecords] = useState([]);
  const [total, setTotal] = useState(null);
  const [searchInput, setSearchInput] = useState("");
  const [query, setQuery] = useState("");
  const [standardType, setStandardType] = useState("");
  const [source, setSource] = useState("");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statsError, setStatsError] = useState("");
  useEffect(() => {
    let active = true;
    fetchStats().then((nextStats) => { if (active) setStats(nextStats); })
      .catch((err) => { if (active) setStatsError(err.message || "Unable to load bioactivity statistics."); });
    return () => { active = false; };
  }, []);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    fetchBioactivity({ limit: PAGE_SIZE, offset, q: query, standard_type: standardType, source })
      .then((page) => {
        if (!active) return;
        setRecords(page?.items || []);
        setTotal(page?.total ?? 0);
      })
      .catch((err) => { if (active) setError(err.message || "Unable to load bioactivity."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [offset, query, standardType, source]);
  const fmtCount = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toLocaleString("en-US") : "-";
  const fmtScore = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toFixed(2) : "-";
  const formatValue = (row) => row.standard_value == null ? "-" : `${row.standard_value}${row.standard_units ? ` ${row.standard_units}` : ""}`;
  const pageNumber = Math.floor(offset / PAGE_SIZE) + 1;
  const pageCount = Math.ceil((total || 0) / PAGE_SIZE);
  const exportRecords = () => downloadCsv("bioactivity-records.csv", [
    ["Compound ID", "Compound", "Target ID", "Target", "Source", "Assay", "Relation", "Value", "Units", "pChEMBL", "Journal", "Year", "Assay ID"],
    ...records.map((record) => [
      record.compound_chembl_id, record.compound_name, record.protein_chembl_id, record.protein_name,
      sourceLabel(record.source), record.standard_type || record.assay_type, record.standard_relation, record.standard_value,
      record.standard_units, record.pchembl_value, record.document_journal, record.document_year, record.assay_chembl_id,
    ]),
  ]);
  return (
    <>
      <header className="dd-card dd-page-head">
        <h1 className="dd-h1">Bioactivity records</h1>
        <p className="dd-sub">{fmtCount(stats?.activities)} measured activities across {fmtCount(stats?.proteins)} targets and {fmtCount(stats?.compounds)} compounds, loaded from {(stats?.sources || []).map((item) => sourceLabel(item.source)).join(", ") || "the configured dataset"}.</p>
        {statsError && <p className="dd-error" role="alert">{statsError}</p>}
      </header>

      <Stats items={[
        { value: fmtCount(stats?.activities), label: "Measured records", icon: <StatArt name="bars" /> },
        { value: fmtCount(stats?.activities_with_pchembl), label: "With pChEMBL", icon: <StatArt name="molecule" /> },
        { value: fmtCount(stats?.standard_types?.length), label: "Standard activity types", icon: <IconGrid /> },
      ]} />

      <div className="dd-card dd-toolbar dd-row-between" style={{ marginTop: 16, flexWrap: "wrap", gap: 12 }}>
        <label className="dd-field">
          <span className="dd-label">Standard activity type</span>
          <select className="dd-select" value={standardType} onChange={(event) => { setOffset(0); setStandardType(event.target.value); }}>
            <option value="">All recorded types</option>
            {(stats?.standard_types || []).map((type) => <option key={type} value={type}>{type}</option>)}
          </select>
        </label>
        <label className="dd-field">
          <span className="dd-label">Source</span>
          <select className="dd-select" value={source} onChange={(event) => { setOffset(0); setSource(event.target.value); }}>
            <option value="">All loaded sources</option>
            {(stats?.sources || []).map((item) => (
              <option key={item.source} value={item.source}>{sourceLabel(item.source)} ({fmtCount(item.activities)})</option>
            ))}
          </select>
        </label>
        <form className="dd-search-form" onSubmit={(event) => { event.preventDefault(); setOffset(0); setQuery(searchInput.trim()); }}>
          <label className="dd-search">
            <IconSearch />
            <input value={searchInput} onChange={(event) => setSearchInput(event.target.value)} placeholder="Search compound, target or assay ID" />
          </label>
          <button type="submit" className="dd-btn dd-btn-ghost">Search</button>
        </form>
      </div>

      <section className="dd-card dd-card-flush dd-mt16">
        <div className="dd-card-head" style={{ padding: "18px 20px 12px" }}>
          <span className="dd-card-title">Records</span>
          <button type="button" className="dd-link" onClick={exportRecords} disabled={!records.length}>Export current page ({fmtCount(records.length)}) CSV →</button>
        </div>
        <div className="dd-table-scroll" tabIndex={0} role="region" aria-label="Bioactivity records table">
        <table className="dd-table">
          <thead>
            <tr>
              <th>Compound</th><th>Target</th><th>Source</th><th>Assay</th><th className="is-num">Value</th>
              <th className="is-num">pChEMBL</th><th>Journal / assay ID</th><th className="is-num">Year</th>
            </tr>
          </thead>
          <tbody>
            {loading ? <tr><td colSpan="8">Loading...</td></tr> : error ? <tr><td colSpan="8">{error}</td></tr> : records.length ? records.map((r, i) => (
              <tr key={`${r.id}-${i}`}>
                <td><span className="dd-cell-name"><span className="is-strong">{r.compound_chembl_id || <Missing />}</span><em>{r.compound_name || <Missing />}</em></span></td>
                <td className="is-strong">{r.protein_name || r.protein_chembl_id || <Missing />}</td>
                <td title={sourceNote(r.source)}>{sourceLabel(r.source)}</td><td>{r.standard_type ? <AssayBadge type={r.standard_type} /> : r.assay_type || <Missing />}</td>
                <td className="is-num">{orMissing(formatValue(r))}</td><td className="is-num" style={{ color: "var(--dd-brand)", fontWeight: 700 }}>{orMissing(fmtScore(r.pchembl_value))}</td>
                <td style={{ color: "var(--dd-mute)" }}>{r.document_journal || r.assay_chembl_id || <Missing />}</td><td className="is-num" style={{ color: "var(--dd-mute)" }}>{r.document_year ?? <Missing />}</td>
              </tr>
            )) : <tr><td colSpan="8">No activity records match these filters.</td></tr>}
          </tbody>
        </table>
        </div>
        <div className="dd-table-foot">
          <span>{loading ? "Loading records..." : `Showing ${fmtCount(offset + (records.length ? 1 : 0))}–${fmtCount(offset + records.length)} of ${fmtCount(total)} · sorted by pChEMBL`}</span>
          <span className="dd-page-actions">
            <button type="button" className="dd-btn dd-btn-ghost" onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))} disabled={offset === 0 || loading}>Previous</button>
            <span>Page {fmtCount(pageNumber)} of {fmtCount(pageCount)}</span>
            <button type="button" className="dd-btn dd-btn-ghost" onClick={() => setOffset(offset + PAGE_SIZE)} disabled={offset + PAGE_SIZE >= (total || 0) || loading}>Next</button>
          </span>
        </div>
      </section>
    </>
  );
}

export default Bioactivity;
