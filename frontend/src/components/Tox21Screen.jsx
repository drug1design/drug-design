import { useState } from "react";
import { api } from "../api.js";

export default function Tox21Screen({ enabled, available, smiles }) {
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  if (!enabled) return null;

  const runScreen = async () => {
    setLoading(true);
    setError("");
    try {
      setResult(await api.admet(smiles));
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="panel" style={{ marginBottom: 20 }}>
      <div className="page-head">
        <div>
          <h2>Exploratory Tox21 assay screen</h2>
          <p>Specific in-vitro assay scores only; not a complete ADMET profile or clinical toxicity result.</p>
        </div>
        <button className="btn ghost" onClick={runScreen} disabled={!available || !smiles || loading}>
          {loading ? "Screening..." : "Run Tox21 screen"}
        </button>
      </div>
      {!available && (
        <p className="note">
          Tox21 is enabled in configuration, but its model or runtime dependencies are unavailable.
        </p>
      )}
      {error && <p className="err">{error}</p>}
      {result && (
        <div className="kv">
          {result.predictions.map((item) => (
            <div key={item.assay} style={{ alignItems: "flex-start" }}>
              <span>
                {item.assay} score (uncalibrated, 0-1)
                <small style={{ display: "block", opacity: 0.7 }}>
                  Test ROC-AUC: {result.metrics?.tasks?.[item.assay]?.roc_auc?.toFixed(3) ?? "unavailable"}
                  {" · "}{result.metrics?.tasks?.[item.assay]?.samples ?? 0} test samples
                </small>
              </span>
              <b className="num">{item.assay_activity_score.toFixed(3)}</b>
            </div>
          ))}
          <p style={{ gridColumn: "1 / -1", opacity: 0.7 }}>
            Random split by SMILES string; related compounds may occur in both sets. One random forest per assay over RDKit fingerprints and descriptors; in-vitro assay activity only, not human toxicity.
            {" "}<a href={result.source_url} target="_blank" rel="noreferrer">Tox21 dataset source</a>
          </p>
        </div>
      )}
    </section>
  );
}
