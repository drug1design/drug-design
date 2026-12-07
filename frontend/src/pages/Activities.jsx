import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api.js";

export default function Activities() {
  const [params, setParams] = useSearchParams();
  const [stats, setStats] = useState(null);
  const [page, setPage] = useState({ items: [], total: 0, limit: 25, offset: 0 });
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [minP, setMinP] = useState("");
  const [error, setError] = useState("");
  const protein = params.get("protein") || "";

  const load = (offset = 0) => {
    api.activities({
      q,
      protein,
      standard_type: type,
      min_pchembl: minP,
      limit: 25,
      offset,
    }).then(setPage).catch((e) => setError(e.message));
  };

  useEffect(() => {
    api.stats().then(setStats).catch(() => {});
    load(0);
  }, [protein]);

  return (
    <main className="page">
      <div className="wrap">
        <div className="page-head">
          <div>
            <h1>Bioactivity Records</h1>
            <p>Each row is a DTI measurement from literature, not a model result.</p>
          </div>
        </div>
        <form className="toolbar" onSubmit={(e) => { e.preventDefault(); load(0); }}>
          <input className="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search compound or assay" />
          <select className="select" value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">All Types</option>
            {(stats?.standard_types || []).map((t) => <option key={t}>{t}</option>)}
          </select>
          <input className="select" type="number" step="0.1" placeholder="min pChEMBL" value={minP} onChange={(e) => setMinP(e.target.value)} />
          {protein && (
            <button type="button" className="btn ghost" onClick={() => setParams({})}>Remove filter {protein}</button>
          )}
          <button className="btn" type="submit">Apply</button>
        </form>
        {error && <p className="err">{error}</p>}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Compound</th>
                <th>Protein</th>
                <th>Type</th>
                <th>Value</th>
                <th>pChEMBL</th>
                <th>Year</th>
              </tr>
            </thead>
            <tbody>
              {page.items.map((a) => (
                <tr key={a.id}>
                  <td>
                    <Link to={`/compounds/${a.compound_chembl_id}`}>{a.compound_name || a.compound_chembl_id}</Link>
                    <div className="mono">{a.compound_chembl_id}</div>
                  </td>
                  <td>
                    <Link to={`/proteins/${a.protein_chembl_id}`}>{a.protein_name}</Link>
                  </td>
                  <td>{a.standard_type} {a.standard_relation || ""}</td>
                  <td className="num">{a.standard_value ?? "—"} {a.standard_units || ""}</td>
                  <td className="num">{a.pchembl_value?.toFixed(2) ?? "—"}</td>
                  <td className="num">{a.document_year ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="pager">
          <span>{page.total.toLocaleString("en-US")} records</span>
          <div>
            <button className="btn ghost" disabled={page.offset === 0} onClick={() => load(Math.max(0, page.offset - page.limit))}>Previous</button>
            {" "}
            <button className="btn ghost" disabled={page.offset + page.limit >= page.total} onClick={() => load(page.offset + page.limit)}>Next</button>
          </div>
        </div>
      </div>
    </main>
  );
}
