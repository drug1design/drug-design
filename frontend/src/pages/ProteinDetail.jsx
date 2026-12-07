import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import EvidenceConfidenceBadge from "../components/EvidenceConfidenceBadge.jsx";
import Viewer from "../components/Viewer.jsx";
import { useI18n } from "../i18n.jsx";

export default function ProteinDetail() {
  const { t } = useI18n();
  const { id } = useParams();
  const [protein, setProtein] = useState(null);
  const [ligands, setLigands] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api.protein(id), api.topLigands(id, 25)])
      .then(([p, l]) => { setProtein(p); setLigands(l); })
      .catch((e) => setError(e.message));
  }, [id]);

  if (error) return <main className="page"><div className="wrap"><p className="err">{error}</p></div></main>;
  if (!protein) return <main className="page"><div className="wrap"><p>Loading...</p></div></main>;

  return (
    <main className="page protein-detail-page">
      <div className="wrap">
        <div className="page-head">
          <div>
            <h1>{protein.name}</h1>
            <p className="mono">{protein.chembl_id}{protein.uniprot_id ? ` Â· ${protein.uniprot_id}` : ""}</p>
          </div>
          <div className="protein-detail-actions">
            <Link className="btn ghost" to={`/report/target/${encodeURIComponent(protein.chembl_id)}`}>
              {t("exportTargetReport")}
            </Link>
            <Link className="btn ghost" to={`/activities?protein=${protein.chembl_id}`}>All Activities</Link>
          </div>
        </div>
        <div className="split protein-detail-layout">
          <section className="panel">
            <div className="kv">
              <div><span>Organism</span><b>{protein.organism || "â€”"}</b></div>
              <div><span>Type</span><b>{protein.target_type || "â€”"}</b></div>
              <div><span>PDB</span><b className="mono">{protein.pdb_id || "â€”"}</b></div>
              <div><span>Activities</span><b className="num">{protein.activity_count.toLocaleString("en-US")}</b></div>
            </div>
            {protein.fasta && (
              <pre className="mono" style={{ marginTop: 16, whiteSpace: "pre-wrap" }}>{protein.fasta}</pre>
            )}
          </section>
          <section className="panel">
            <h3>Target structure · EGFR</h3>
            <p className="note">PDB 1M17 · ligand AQ4 · RCSB</p>
            <div className="protein-viewer-shell">
              <span className="protein-viewer-live"><i /> LIVE</span>
              <Viewer
                pdbId="1M17"
                title={protein.name}
                focusResidue="AQ4"
                compact
                className="protein-viewer-stage"
              />
              <div className="protein-viewer-label protein-viewer-label-left">
                {protein.chembl_id === "CHEMBL203"
                  ? "EGFR"
                  : protein.name?.match(/\b[A-Z]{2,10}\b/)?.[0] || protein.chembl_id}
              </div>
              <div className="protein-viewer-label protein-viewer-label-right">
                RCSB · PDB 1M17
              </div>
            </div>
          </section>
        </div>
        <section className="panel" style={{ marginTop: 16 }}>
          <h3>Strongest Known Bindings (Highest pChEMBL per Compound)</h3>
          <p className="note">Historical ChEMBL bioactivity evidence.</p>
          <div className="table-wrap" style={{ marginTop: 12 }}>
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Compound</th>
                  <th>pChEMBL</th>
                  <th>Type</th>
                  <th>Value</th>
                  <th>Evidence confidence</th>
                </tr>
              </thead>
              <tbody>
                {ligands.map((r, i) => (
                  <tr key={r.chembl_id}>
                    <td className="num">{i + 1}</td>
                    <td>
                      <Link to={`/compounds/${r.chembl_id}`}><strong>{r.name || r.chembl_id}</strong></Link>
                      <div className="mono">{r.chembl_id}</div>
                    </td>
                    <td className="num">{r.pchembl_value.toFixed(2)}</td>
                    <td>{r.standard_type}</td>
                    <td className="num">{r.standard_value ?? "â€”"} {r.standard_units || ""}</td>
                    <td><EvidenceConfidenceBadge confidence={r.evidence_confidence} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </main>
  );
}
