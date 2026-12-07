import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";

const DATASET_LABELS = { davis: "DAVIS", kiba: "KIBA", bindingdb_kd: "BindingDB Kd" };
const fmt = (value, digits = 3) => Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : "—";

export default function Predict() {
  const [status, setStatus] = useState(null);
  const [targetQuery, setTargetQuery] = useState("");
  const [targets, setTargets] = useState([]);
  const [selectedTarget, setSelectedTarget] = useState("");
  const [targetLabel, setTargetLabel] = useState("");
  const [sequence, setSequence] = useState("");
  const [dataset, setDataset] = useState("davis");
  const [smilesText, setSmilesText] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const available = useMemo(() => Object.keys(status?.datasets || {}), [status]);
  const report = status?.datasets?.[dataset];

  useEffect(() => { api.baselineStatus().then(setStatus).catch((e) => setError(e.message)); }, []);
  useEffect(() => {
    const timer = setTimeout(() => {
      api.proteins({ q: targetQuery || undefined, limit: 20 })
        .then((data) => setTargets(data.items || []))
        .catch(() => setTargets([]));
    }, 180);
    return () => clearTimeout(timer);
  }, [targetQuery]);
  useEffect(() => {
    if (!available.length) return;
    if (!available.includes(dataset)) setDataset(available[0]);
  }, [available, dataset]);

  const selectTarget = async (id) => {
    setSelectedTarget(id);
    if (!id) { setSequence(""); setTargetLabel(""); return; }
    try {
      const target = await api.protein(id);
      setSequence((target.fasta || "").split("\n").filter((line) => !line.startsWith(">")).join("").replace(/\s/g, ""));
      setTargetLabel(`${target.name} · ${target.chembl_id}`);
    } catch (e) { setError(e.message); }
  };

  const run = async (event) => {
    event.preventDefault();
    setError(""); setResult(null);
    const cleanSequence = sequence.split("\n").filter((line) => !line.startsWith(">")).join("").replace(/\s/g, "").toUpperCase();
    const smiles = smilesText.split(/[\n,]/).map((item) => item.trim()).filter(Boolean);
    if (!cleanSequence) return setError("Choose a target with a stored sequence or paste a FASTA sequence.");
    if (!smiles.length) return setError("Enter at least one compound SMILES.");
    setLoading(true);
    try {
      setResult(await api.baselinePredict({ dataset, target_sequence: cleanSequence, smiles }));
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  };

  return <main className="page"><div className="wrap screening-page">
    <div className="page-head"><div><h1>Screening</h1><p>Random Forest binding-affinity baseline · computed predictions include calibrated uncertainty and applicability checks.</p></div></div>
    {available.length > 0 && <section className="panel screening-metrics"><div className="section-head"><div><span>Measured holdout evaluation</span><h2>{DATASET_LABELS[dataset]} · TDC test split</h2></div><label className="dataset-picker">Dataset<select className="select" value={dataset} onChange={(e) => { setDataset(e.target.value); setResult(null); }}>{available.map((name) => <option value={name} key={name}>{DATASET_LABELS[name] || name}</option>)}</select></label></div>
      {report?.test_metrics ? <div className="baseline-metrics">
        <div><b>{fmt(report.test_metrics.rmse)}</b><span>RMSE · {report.affinity_scale}</span></div><div><b>{fmt(report.test_metrics.pearson)}</b><span>Pearson r</span></div><div><b>{fmt(report.test_metrics.spearman)}</b><span>Spearman ρ</span></div><div><b>{fmt(report.test_metrics.concordance_index)}</b><span>Concordance index</span></div>
      </div> : <p>Measured test metrics are not available for this dataset.</p>}
      {report?.usable_rows?.test != null && <p className="screening-metric-note">Computed on {report.usable_rows.test.toLocaleString()} usable TDC test rows. Split: random 70/10/20, seed 42. Source-file SHA-256: <code>{report.data_sha256}</code></p>}
    </section>}
    {!status?.available && <section className="panel"><h2>Trained baseline unavailable</h2><p>No persisted model and measured metric file are available to this API yet. Predictions are disabled until training finishes and the artifacts are installed.</p></section>}
    {status?.available && <form className="panel screening-form" onSubmit={run}>
      <div className="screening-form-head"><div><h2>Target → compounds</h2><p>Choose a target from the loaded records or paste a protein sequence, then provide SMILES to score.</p></div></div>
      <div className="screening-input-grid"><label>Training dataset<select className="select" value={dataset} onChange={(e) => { setDataset(e.target.value); setResult(null); }}>{available.map((name) => <option value={name} key={name}>{DATASET_LABELS[name] || name}</option>)}</select></label>
        <label>Find target<input className="search" value={targetQuery} onChange={(e) => setTargetQuery(e.target.value)} placeholder="Search target name or ChEMBL ID" /></label>
        <label>Loaded target<select className="select" value={selectedTarget} onChange={(e) => selectTarget(e.target.value)}><option value="">Select a target</option>{targets.map((target) => <option value={target.chembl_id} key={target.chembl_id}>{target.name} · {target.chembl_id}</option>)}</select></label>
      </div>
      <label className="screening-wide-label">Target protein sequence {targetLabel && <small>{targetLabel}</small>}<textarea value={sequence} onChange={(e) => setSequence(e.target.value)} placeholder="Paste FASTA sequence or select a loaded target above" rows={5} /></label>
      <label className="screening-wide-label">Compound SMILES <small>One per line, up to 50 compounds</small><textarea value={smilesText} onChange={(e) => setSmilesText(e.target.value)} placeholder={'CC(=O)Oc1ccccc1C(=O)O\nCCN(CC)CCOc1ccc2nc(S(N)(=O)=O)sc2c1'} rows={4} /></label>
      <div className="screening-actions"><button className="btn" type="submit" disabled={loading}>{loading ? "Computing…" : "Run baseline prediction"}</button><span>Invalid SMILES are reported; out-of-domain queries return no affinity value.</span></div>
    </form>}
    {error && <p className="err screening-error">{error}</p>}
    {result && <section className="panel screening-results"><div className="page-head"><div><h2>Computed results</h2><p>{targetLabel || "User-supplied target sequence"} · {DATASET_LABELS[result.dataset] || result.dataset} · {result.affinity_scale}</p></div></div>
      <div className="table-wrap"><table><thead><tr><th>#</th><th>SMILES</th><th>Predicted affinity</th><th>90% uncertainty interval</th><th>Domain confidence</th><th>Applicability domain</th></tr></thead><tbody>
        {result.results.map((item, index) => <tr key={`${index}-${item.input}`}><td>{index + 1}</td><td className="screening-smiles">{item.input}</td><td className="num">{item.prediction == null ? "—" : fmt(item.prediction, 4)}</td><td className="num">{item.uncertainty?.lower == null ? item.uncertainty?.status : `${fmt(item.uncertainty.lower, 3)} to ${fmt(item.uncertainty.upper, 3)}`}</td><td><span className={`confidence-pill confidence-${item.confidence || "low"}`}>{item.confidence || "low"}</span></td><td>{item.applicability_domain?.status || "not evaluated"}{item.error && <small className="screening-row-error">{item.error}</small>}</td></tr>)}
      </tbody></table></div>
      <p className="screening-metric-note">Affinity estimates are model outputs with a validation-calibrated interval. Values outside the training applicability domain are withheld. These scores are not ChEMBL measurements.</p>
    </section>}
  </div></main>;
}
