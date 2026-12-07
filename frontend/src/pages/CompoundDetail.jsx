import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import EvidenceConfidenceBadge from "../components/EvidenceConfidenceBadge.jsx";
import Tox21Screen from "../components/Tox21Screen.jsx";

export default function CompoundDetail() {
  const { id } = useParams();
  const [compound, setCompound] = useState(null);
  const [acts, setActs] = useState({ items: [], total: 0 });
  const [error, setError] = useState("");
  const [tox21Enabled, setTox21Enabled] = useState(false);
  const [tox21Available, setTox21Available] = useState(false);
  const [featureFlagsError, setFeatureFlagsError] = useState(false);

  useEffect(() => {
    Promise.all([api.compound(id), api.activities({ compound: id, limit: 50 })])
      .then(([c, a]) => { setCompound(c); setActs(a); })
      .catch((e) => setError(e.message));
    api.features()
      .then((flags) => {
        setTox21Enabled(flags.ENABLE_TOX21 === true);
        setTox21Available(flags.TOX21_AVAILABLE === true);
      })
      .catch(() => setFeatureFlagsError(true));
  }, [id]);

  if (error) return <main className="page"><div className="wrap"><p className="err">{error}</p></div></main>;
  if (!compound) return <main className="page"><div className="wrap"><p>Loading...</p></div></main>;

  return (
    <main className="page">
      <div className="wrap">
        <div className="page-head">
          <div>
            <h1>{compound.name || compound.chembl_id}</h1>
            <p className="mono">{compound.chembl_id}</p>
          </div>
          <a className="btn ghost" href={`https://www.ebi.ac.uk/chembl/compound_report_card/${compound.chembl_id}/`} target="_blank" rel="noreferrer">ChEMBL</a>
        </div>
        <div className="kv" style={{ marginBottom: 20 }}>
          <div><span>Molecular weight</span><b className="num">{compound.molecular_weight?.toFixed(2) ?? "—"}</b></div>
          <div><span>AlogP</span><b className="num">{compound.alogp?.toFixed(2) ?? "—"}</b></div>
          <div><span>Max phase</span><b className="num">{compound.max_phase ?? "—"}</b></div>
          <div><span>RO5 violations</span><b className="num">{compound.ro5_violations ?? "—"}</b></div>
          <div><span>Lipinski rule</span><b className="num">{compound.lipinski ? (compound.lipinski.passes ? "Pass" : "Review") : "—"}</b></div>
          <div><span>TPSA</span><b className="num">{compound.tpsa?.toFixed(2) ?? "—"}</b></div>
          <div><span>H-bond donors</span><b className="num">{compound.hbd ?? "—"}</b></div>
          <div><span>H-bond acceptors</span><b className="num">{compound.hba ?? "—"}</b></div>
          <div><span>Rotatable bonds</span><b className="num">{compound.rotatable_bonds ?? "—"}</b></div>
        </div>
        {!compound.chemistry_status?.available && compound.chemistry_status?.reason && (
          <p className="note">{compound.chemistry_status.reason}</p>
        )}
        <div className="panel" style={{ marginBottom: 20 }}>
          <h3>SMILES</h3>
          <p className="mono" style={{ color: "var(--ink)" }}>{compound.smiles || "Not available"}</p>
        </div>
        {featureFlagsError && <p className="note">Optional screening features are unavailable.</p>}
        <Tox21Screen enabled={tox21Enabled} available={tox21Available} smiles={compound.smiles} />
        <div className="panel">
          <h3>Activity Records ({acts.total.toLocaleString("en-US")})</h3>
          <div className="table-wrap" style={{ marginTop: 12 }}>
            <table>
              <thead>
                <tr>
                  <th>Protein</th>
                  <th>Type</th>
                  <th>Value</th>
                  <th>pChEMBL</th>
                  <th>Assay</th>
                  <th>Evidence confidence</th>
                </tr>
              </thead>
              <tbody>
                {acts.items.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <Link to={`/proteins/${a.protein_chembl_id}`}>{a.protein_name}</Link>
                      <div className="mono">{a.protein_chembl_id}</div>
                    </td>
                    <td>{a.standard_type}</td>
                    <td className="num">{a.standard_value ?? "—"} {a.standard_units || ""}</td>
                    <td className="num">{a.pchembl_value?.toFixed(2) ?? "—"}</td>
                    <td className="mono">{a.assay_chembl_id}</td>
                    <td><EvidenceConfidenceBadge confidence={a.evidence_confidence} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </main>
  );
}
