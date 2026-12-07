import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";

export default function Compounds() {
  const [q, setQ] = useState("");
  const [page, setPage] = useState({ items: [], total: 0, limit: 25, offset: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = (offset = 0, query = q) => {
    setLoading(true);
    api.compounds({ q: query, limit: 25, offset })
      .then(setPage)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(0, ""); }, []);

  return (
    <main className="page">
      <div className="wrap">
        <div className="page-head">
          <div>
            <h1>Compounds</h1>
            <p>Search by name, ChEMBL ID, or SMILES.</p>
          </div>
        </div>
        <form className="toolbar" onSubmit={(e) => { e.preventDefault(); load(0); }}>
          <input className="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Example: Erlotinib or CHEMBL553" />
          <button className="btn" type="submit">Search</button>
        </form>
        {error && <p className="err">{error}</p>}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Compound</th>
                <th>MW</th>
                <th>AlogP</th>
                <th>Phase</th>
                <th>Activities</th>
              </tr>
            </thead>
            <tbody>
              {!loading && page.items.map((c) => (
                <tr key={c.chembl_id}>
                  <td>
                    <Link to={`/compounds/${c.chembl_id}`}><strong>{c.name || "—"}</strong></Link>
                    <div className="mono">{c.chembl_id}</div>
                  </td>
                  <td className="num">{c.molecular_weight?.toFixed(1) ?? "—"}</td>
                  <td className="num">{c.alogp?.toFixed(2) ?? "—"}</td>
                  <td className="num">{c.max_phase ?? "—"}</td>
                  <td className="num">{c.activity_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {loading && <p className="note">Loading...</p>}
        <div className="pager">
          <span>{page.total.toLocaleString("en-US")} results</span>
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
