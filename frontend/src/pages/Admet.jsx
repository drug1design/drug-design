import React, { useEffect, useState } from "react";
import { KV } from "../components/ui.jsx";
import { IconSearch } from "../components/Icons.jsx";
import { admet, fetchCompound, fetchCompounds, fetchModelStatus } from "../api.js";

const formatNumber = (value, digits = 2) => (
  value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value))
    ? Number(value).toFixed(digits)
    : "Not available"
);

function Admet() {
  const [compound, setCompound] = useState(null);
  const [compoundQuery, setCompoundQuery] = useState("Gefitinib");
  const [modelStatus, setModelStatus] = useState(null);
  const [admetResult, setAdmetResult] = useState(null);
  const [loading, setLoading] = useState(true);
  const [predicting, setPredicting] = useState(false);
  const [error, setError] = useState("");
  const [statusError, setStatusError] = useState("");

  const loadCompound = async (query) => {
    const page = await fetchCompounds({ q: query.trim(), limit: 1 });
    const first = page?.items?.[0];
    if (!first?.chembl_id) throw new Error(`No ChEMBL compound matches "${query}".`);
    return fetchCompound(first.chembl_id);
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      loadCompound("Gefitinib")
        .then((nextCompound) => { if (active) setCompound(nextCompound); })
        .catch((err) => { if (active) setError(err.message || "Unable to load compound."); }),
      fetchModelStatus()
        .then((nextStatus) => { if (active) setModelStatus(nextStatus); })
        .catch((err) => { if (active) setStatusError(err.message || "Unable to load model status."); }),
    ])
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const selectCompound = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError("");
    setAdmetResult(null);
    try {
      const nextCompound = await loadCompound(compoundQuery);
      setCompound(nextCompound);
    } catch (err) {
      setError(err.message || "Unable to load compound.");
    } finally {
      setLoading(false);
    }
  };

  const runAdmet = async () => {
    if (!compound?.smiles) {
      setError("The selected ChEMBL record has no SMILES.");
      return;
    }
    setPredicting(true);
    setError("");
    try {
      setAdmetResult(await admet(compound.smiles));
    } catch (err) {
      setAdmetResult(null);
      setError(err.message || "ADMET prediction failed.");
    } finally {
      setPredicting(false);
    }
  };

  const predictions = Array.isArray(admetResult?.predictions) ? admetResult.predictions : [];
  const lipinskiValues = [
    { k: "Molecular weight", v: formatNumber(compound?.molecular_weight), rule: "≤ 500 Da" },
    { k: "cLogP", v: formatNumber(compound?.logp ?? compound?.alogp), rule: "≤ 5" },
    { k: "H-bond donors", v: formatNumber(compound?.hbd, 0), rule: "≤ 5" },
    { k: "H-bond acceptors", v: formatNumber(compound?.hba, 0), rule: "≤ 10" },
    { k: "TPSA", v: formatNumber(compound?.tpsa), rule: "Å²" },
    { k: "Rotatable bonds", v: formatNumber(compound?.rotatable_bonds, 0), rule: "" },
  ];
  const admetAvailable = Boolean(modelStatus?.admet?.available);

  return (
    <>
      <header className="dd-card dd-page-head">
        <h1 className="dd-h1">Compound properties and ADMET availability</h1>
        <p className="dd-sub">Compound descriptors come from the ChEMBL record and enabled chemistry tools. Model predictions are shown only when the server reports an active model.</p>
      </header>

      <form className="dd-card dd-toolbar dd-search-form dd-mt16" onSubmit={selectCompound}>
        <label className="dd-search">
          <IconSearch />
          <input value={compoundQuery} onChange={(event) => setCompoundQuery(event.target.value)} placeholder="Search compound name or ChEMBL ID" />
        </label>
        <button type="submit" className="dd-btn dd-btn-ghost" disabled={loading}>Load compound</button>
      </form>

      {error && <section className="dd-card dd-mt16" role="alert">{error}</section>}
      <div className="dd-split dd-mt16">
        <section className="dd-card">
          <div className="dd-card-head"><span className="dd-card-title">Selected ChEMBL compound</span></div>
          {loading && <p className="dd-tiny">Loading compound...</p>}
          {!loading && compound && (
            <>
              <h2 className="dd-admet-compound-name">{compound.name || compound.chembl_id}</h2>
              <p className="dd-tiny">{compound.chembl_id} · max phase {compound.max_phase ?? "not reported"}</p>
              <label className="dd-label dd-admet-smiles-label" htmlFor="admet-smiles">ChEMBL SMILES</label>
              <textarea id="admet-smiles" className="dd-admet-smiles" value={compound.smiles || ""} readOnly rows={4} />
              <p className="dd-tiny">Property source: {compound.chemistry_status?.available ? "calculated by the server's chemistry toolkit" : compound.lipinski?.source || "stored ChEMBL properties"}.</p>
            </>
          )}
        </section>

        <section className="dd-card">
          <div className="dd-card-head"><span className="dd-card-title">Measured/calculated molecular properties</span></div>
          {!loading && compound && (
            <>
              <KV rows={lipinskiValues} />
              <p className="dd-admet-verdict">
                Lipinski rule of five: {compound.lipinski?.passes == null
                  ? "Not available for this record."
                  : compound.lipinski.passes
                    ? `Pass (${compound.lipinski.violations ?? 0} violations).`
                    : `Does not pass (${compound.lipinski.violations ?? "count unavailable"} violations).`}
              </p>
            </>
          )}
        </section>

        <section className="dd-card dd-admet-status">
          <div className="dd-card-head"><span className="dd-card-title">ADMET model status</span></div>
          {!modelStatus && <p className="dd-tiny">{statusError || (loading ? "Loading model status..." : "Model status is unavailable.")}</p>}
          {modelStatus && (
            <>
              <p>{admetAvailable ? `${modelStatus.admet.type || "ADMET model"} is reported available by the server.` : "No active ADMET prediction model is available on this server."}</p>
              <p className="dd-tiny">{modelStatus.admet?.scope || "ADMET predictions are not provided."}</p>
              {modelStatus.admet?.reason && <p className="dd-tiny">{modelStatus.admet.reason}</p>}
              {admetAvailable && (
                <button type="button" className="dd-btn dd-btn-primary" onClick={runAdmet} disabled={predicting || loading || !compound?.smiles}>
                  {predicting ? "Predicting..." : "Run available toxicity model"}
                </button>
              )}
              {admetResult && (
                <div className="dd-admet-predictions">
                  {predictions.length
                    ? predictions.map((prediction, index) => (
                        <div className="dd-kv" key={`${prediction.assay || prediction.endpoint || prediction.name || "endpoint"}-${index}`}>
                          <dt>
                            {prediction.assay || prediction.endpoint || prediction.name || "Assay endpoint"}
                            {prediction.holdout_roc_auc != null && (
                              <span className="dd-tiny"> · holdout ROC AUC {formatNumber(prediction.holdout_roc_auc, 3)}</span>
                            )}
                          </dt>
                          <dd>{prediction.label || prediction.prediction || formatNumber(
                            prediction.assay_activity_score ?? prediction.probability ?? prediction.score ?? prediction.value,
                            3,
                          )}</dd>
                        </div>
                      ))
                    : <p className="dd-tiny">{admetResult.detail || "The model returned no endpoint predictions."}</p>}
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </>
  );
}

export default Admet;
