import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

export default function Proteins() {
  const [page, setPage] = useState({ items: [], total: 0, limit: 25, offset: 0 });
  const [q, setQ] = useState("");
  const [error, setError] = useState("");

  const load = (offset = 0, query = q) => {
    api.proteins({ q: query, limit: 25, offset }).then(setPage).catch((e) => setError(e.message));
  };

  useEffect(() => { load(0, ""); }, []);

  return (
    <main className="page">
      <div className="wrap">
        <div className="page-head">
          <div>
            <h1>Target Proteins</h1>
            <p>Targets imported from ChEMBL with activity record counts.</p>
          </div>
        </div>
        <form className="toolbar" onSubmit={(e) => { e.preventDefault(); load(0); }}>
          <input className="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="EGFR or CHEMBL203 or 1M17" />
          <button className="btn" type="submit">Search</button>
        </form>
        {error && <p className="err">{error}</p>}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Protein</th>
                <th>Organism</th>
                <th>Type</th>
                <th>PDB</th>
                <th>Activities</th>
              </tr>
            </thead>
            <tbody>
              {page.items.map((p) => (
                <tr key={p.chembl_id}>
                  <td>
                    <Link to={`/proteins/${p.chembl_id}`}><strong>{p.name}</strong></Link>
                    <div className="mono">{p.chembl_id}{p.uniprot_id ? ` · ${p.uniprot_id}` : ""}</div>
                  </td>
                  <td>{p.organism || "—"}</td>
                  <td>{p.target_type || "—"}</td>
                  <td className="mono">{p.pdb_id || "—"}</td>
                  <td className="num">{p.activity_count.toLocaleString("en-US")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="pager">
          <span>
            {page.total === 0
              ? "0 targets"
              : `${page.offset + 1}-${Math.min(page.offset + page.limit, page.total)} of ${page.total.toLocaleString("en-US")} targets`}
          </span>
          <div>
            <button
              className="btn ghost"
              disabled={page.offset === 0}
              onClick={() => load(Math.max(0, page.offset - page.limit))}
            >
              Previous
            </button>
            {" "}
            <button
              className="btn ghost"
              disabled={page.offset + page.limit >= page.total}
              onClick={() => load(page.offset + page.limit)}
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </main>
  );
}
