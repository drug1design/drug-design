/* Protein target index and linked PDB structures. */

import React, { useEffect, useRef, useState } from "react";
import { Bar, PageSizeSelect } from "../components/ui.jsx";
import LazyMount from "../components/LazyMount.jsx";
import { IconChevron, IconSearch } from "../components/Icons.jsx";
import Viewer from "../components/Viewer.jsx";
import { fetchTargets } from "../api.js";
import { sourceLabel, sourceNote } from "../lib/sources.js";

const count = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toLocaleString("en-US") : "-";
const PAGE_SIZES = [6, 50, 100, 200, 300];

function Targets() {
  const [targets, setTargets] = useState([]);
  const [targetCount, setTargetCount] = useState(null);
  const [searchInput, setSearchInput] = useState("");
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [pageSize, setPageSize] = useState(PAGE_SIZES[0]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedTarget, setSelectedTarget] = useState(null);
  const detailDialog = useRef(null);
  useEffect(() => {
    const dialog = detailDialog.current;
    if (selectedTarget && dialog && !dialog.open) dialog.showModal();
  }, [selectedTarget]);
  const closeDetails = () => detailDialog.current?.close();
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    (async () => {
      try {
        const page = await fetchTargets({ limit: pageSize, offset, q: query });
        if (active) {
          setTargets(page?.items || []);
          setTargetCount(page?.total ?? 0);
        }
      } catch (err) { if (active) setError(err.message || "Unable to load targets."); }
      finally { if (active) setLoading(false); }
    })();
    return () => { active = false; };
  }, [offset, pageSize, query]);
  const maxActivityCount = Math.max(1, ...targets.map((target) => Number(target.activity_count) || 0));
  const pageNumber = Math.floor(offset / pageSize) + 1;
  const pageCount = Math.ceil((targetCount || 0) / pageSize);
  return (
    <>
      <header className="dd-card dd-page-head">
        <h1 className="dd-h1">Targets in the index</h1>
        <p className="dd-sub">{count(targetCount)} protein targets with measured bioactivity, loaded from ChEMBL, DAVIS, BindingDB and KIBA. A 3D structure is shown when a linked PDB entry is available.</p>
      </header>

      <div className="dd-card dd-toolbar dd-row-between" style={{ marginTop: 16, flexWrap: "wrap", gap: 12 }}>
        <span className="dd-row-between" style={{ gap: 12, flexWrap: "wrap" }}>
          <span className="dd-pill is-on">{count(targetCount)} targets</span>
          <PageSizeSelect value={pageSize} options={PAGE_SIZES} disabled={loading} onChange={(size) => { setOffset(0); setPageSize(size); }} />
        </span>
        <form className="dd-search-form" onSubmit={(event) => { event.preventDefault(); setOffset(0); setQuery(searchInput.trim()); }}>
          <label className="dd-search">
            <IconSearch />
            <input value={searchInput} onChange={(event) => setSearchInput(event.target.value)} placeholder="Search name, ChEMBL, UniProt or PDB" />
          </label>
          <button type="submit" className="dd-btn dd-btn-ghost">Search</button>
        </form>
      </div>

      <div className="dd-grid-3 dd-mt16">
        {loading && <div className="dd-card">Loading...</div>}
        {!loading && error && <div className="dd-card">{error}</div>}
        {!loading && !error && targets.map((t) => (
          <article className="dd-target" key={t.chembl_id}>
            {t.pdb_id
              ? <LazyMount className="dd-target-viewer-slot is-clickable" onOpen={() => setSelectedTarget(t)} placeholder={<div className="dd-target-viewer" aria-hidden="true" />}><Viewer pdbId={t.pdb_id} title={`${t.name || t.chembl_id} protein structure`} compact modes uniprotId={t.uniprot_id || ""} className="dd-target-viewer" /></LazyMount>
              : <div className="dd-target-no-structure">No PDB structure available</div>}
            {/* The whole text part of the card opens the details; the button keeps it reachable by keyboard. */}
            <div className="dd-target-body is-clickable" onClick={() => setSelectedTarget(t)}>
              <div className="dd-target-top">
                <button
                  type="button"
                  className="dd-target-open"
                  onClick={() => setSelectedTarget(t)}
                  aria-label={`View ${t.name || t.chembl_id || "target"} details`}
                >
                  <span>{t.name || t.chembl_id || "-"}</span>
                  <IconChevron aria-hidden="true" />
                </button>
              </div>
              <div className="dd-target-desc">{t.organism || t.target_type || "-"}</div>
              <div className="dd-target-meta">{t.uniprot_id || "-"} / {t.target_type || "-"} / {t.pdb_id || "-"} / {sourceLabel(t.source)}</div>
              <div className="dd-target-counts">
                <div><b>{count(t.activity_count)}</b><span>records</span></div>
              </div>
              <Bar pct={Math.round((Number(t.activity_count) || 0) / maxActivityCount * 100)} />
            </div>
          </article>
        ))}
        {!loading && !error && !targets.length && <div className="dd-card">No protein targets match this search.</div>}
      </div>
      {!loading && !error && (
        <div className="dd-card dd-table-foot dd-mt16">
          <span>{targets.length ? `Showing ${count(offset + 1)}–${count(Math.min(offset + targets.length, targetCount || 0))} of ${count(targetCount)}` : `No targets found (${count(targetCount)} total matches)`}</span>
          <span className="dd-page-actions">
            <button type="button" className="dd-btn dd-btn-ghost" onClick={() => setOffset(Math.max(0, offset - pageSize))} disabled={offset === 0}>Previous</button>
            <span>Page {count(pageNumber)} of {count(pageCount)}</span>
            <button type="button" className="dd-btn dd-btn-ghost" onClick={() => setOffset(offset + pageSize)} disabled={offset + pageSize >= (targetCount || 0)}>Next</button>
          </span>
        </div>
      )}
      <dialog
        ref={detailDialog}
        className="dd-target-dialog"
        aria-labelledby="dd-target-dialog-title"
        onClose={() => setSelectedTarget(null)}
      >
        {selectedTarget && (
          <>
            <div className="dd-target-dialog-head">
              <div>
                <h2 id="dd-target-dialog-title">{selectedTarget.name || selectedTarget.chembl_id}</h2>
                <p>{selectedTarget.organism || selectedTarget.target_type || "Protein target"}</p>
              </div>
              <button type="button" className="dd-target-dialog-close" onClick={closeDetails} aria-label="Close target details">×</button>
            </div>
            <div className="dd-target-detail">
              {selectedTarget.pdb_id
                ? <Viewer pdbId={selectedTarget.pdb_id} title={`${selectedTarget.name || selectedTarget.chembl_id} protein structure`} modes spin="always" uniprotId={selectedTarget.uniprot_id || ""} className="dd-target-detail-viewer" />
                : <div className="dd-target-no-structure">No PDB structure available</div>}
              <dl className="dd-target-facts">
                <div><dt>Identifier</dt><dd>{selectedTarget.chembl_id || "-"}</dd></div>
                <div><dt>Source</dt><dd title={sourceNote(selectedTarget.source)}>{sourceLabel(selectedTarget.source)}</dd></div>
                <div><dt>UniProt</dt><dd>{selectedTarget.uniprot_id || "-"}</dd></div>
                <div><dt>PDB structure</dt><dd>{selectedTarget.pdb_id || "-"}</dd></div>
                <div><dt>Bioactivity records</dt><dd>{count(selectedTarget.activity_count)}</dd></div>
              </dl>
            </div>
            {selectedTarget.pdb_id && (
              <a className="dd-btn dd-btn-ghost dd-target-rcsb" href={`https://www.rcsb.org/structure/${encodeURIComponent(selectedTarget.pdb_id)}`} target="_blank" rel="noreferrer">
                Open structure at RCSB PDB
              </a>
            )}
          </>
        )}
      </dialog>
    </>
  );
}

export default Targets;
