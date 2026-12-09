/* Predictions from the configured Davis RandomForest affinity model. */

import React, { useEffect, useState } from "react";
import { KV } from "../components/ui.jsx";
import { IconPlay } from "../components/Icons.jsx";
import { fetchBaselineStatus, fetchCompounds, fetchStats, fetchTarget, fetchTargets, screen } from "../api.js";
import { downloadCsv } from "../lib/utils.js";

const COMPOUND_LIMIT = 50;

function Screening() {
  const [targets, setTargets] = useState([]);
  const [compounds, setCompounds] = useState([]);
  const [stats, setStats] = useState(null);
  const [baselineStatus, setBaselineStatus] = useState(null);
  const [targetIndex, setTargetIndex] = useState(0);
  const [hits, setHits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [runError, setRunError] = useState("");
  const [elapsed, setElapsed] = useState(null);
  const [affinityScale, setAffinityScale] = useState("");
  useEffect(() => {
    let active = true;
    (async () => {
      const [nextStats, targetPage, compoundPage, status] = await Promise.all([
        fetchStats(), fetchTargets({ limit: 100, offset: 0 }), fetchCompounds({ limit: COMPOUND_LIMIT }), fetchBaselineStatus(),
      ]);
      const allTargets = [...(targetPage?.items || [])];
      for (let offset = 100; offset < (targetPage?.total || 0); offset += 100) {
        const nextPage = await fetchTargets({ limit: 100, offset });
        allTargets.push(...(nextPage?.items || []));
      }
      if (active) {
        setStats(nextStats); setTargets(allTargets); setCompounds(compoundPage?.items || []); setBaselineStatus(status);
      }
    })()
      .catch((err) => { if (active) setError(err.message || "Unable to load screening data."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const selectedTarget = targets[targetIndex] || null;
  const formatCount = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toLocaleString("en-US") : "-";
  const formatScore = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toFixed(2) : "-";
  const davisMetrics = baselineStatus?.datasets?.davis;
  const runScreen = async () => {
    if (!selectedTarget) { setRunError("No target is available."); return; }
    setRunning(true); setRunError(""); setElapsed(null); setAffinityScale("");
    const started = Date.now();
    try {
      const detail = await fetchTarget(selectedTarget.chembl_id);
      if (!detail?.fasta) throw new Error("The selected target has no protein sequence.");
      const smiles = compounds.map((item) => item.smiles).filter((value) => typeof value === "string" && value.trim()).slice(0, 50);
      if (!smiles.length) throw new Error("No valid SMILES are available in the compound page.");
      const result = await screen({ dataset: "davis", target_sequence: detail.fasta, smiles });
      const items = (Array.isArray(result?.results) ? result.results : [])
        .slice()
        .sort((a, b) => {
          const left = Number.isFinite(Number(a?.prediction)) ? Number(a.prediction) : -Infinity;
          const right = Number.isFinite(Number(b?.prediction)) ? Number(b.prediction) : -Infinity;
          return right - left;
        });
      setHits(items.map((item, index) => {
        const compound = compounds.find((candidate) => candidate.smiles === item.input);
        return {
          n: index + 1,
          name: compound?.name || compound?.chembl_id || item.input,
          id: compound?.chembl_id || "",
          input: item.input,
          prediction: item.valid === false ? "Invalid SMILES" : Number.isFinite(Number(item.prediction)) ? formatScore(item.prediction) : "No prediction",
          uncertainty: item.uncertainty,
          confidence: item.confidence || "Not assigned",
          domain: item.applicability_domain?.status || (item.valid === false ? "Invalid input" : "Not assessed"),
          valid: item.valid,
        };
      }));
      setAffinityScale(result.affinity_scale || "Not reported by model");
      setElapsed(((Date.now() - started) / 1000).toFixed(2));
    } catch (err) { setHits([]); setRunError(err.message || "Screening request failed."); }
    finally { setRunning(false); }
  };
  const exportHits = () => downloadCsv("davis-screening-results.csv", [
    ["Rank", "Compound", "ChEMBL ID", "Input SMILES", `Prediction (${affinityScale || "model scale"})`, "Interval lower", "Interval upper", "Confidence", "Applicability domain"],
    ...hits.map((hit) => [
      hit.n, hit.name, hit.id, hit.input, hit.prediction,
      hit.uncertainty?.lower, hit.uncertainty?.upper, hit.confidence, hit.domain,
    ]),
  ]);
  const selectedTargetOption = (target) => `${target.name || target.chembl_id} (${target.chembl_id})`;
  return (
    <>
      <header className="dd-card dd-page-head">
        <h1 className="dd-h1">Screen compounds against a protein target</h1>
        <p className="dd-sub">Run the configured DAVIS RandomForest model against one protein sequence and the first {COMPOUND_LIMIT} ChEMBL compounds returned by the activity-ranked compound index.</p>
      </header>

      <section className="dd-card dd-mt16">
        <div className="dd-controls">
          <div className="dd-field">
            <span className="dd-label">Target</span>
            <select className="dd-select" value={selectedTarget?.chembl_id || ""} onChange={(event) => setTargetIndex(targets.findIndex((target) => target.chembl_id === event.target.value))} disabled={loading || !targets.length}>
              {targets.map((target) => <option key={target.chembl_id} value={target.chembl_id}>{selectedTargetOption(target)}</option>)}
            </select>
          </div>
          <div className="dd-field">
            <span className="dd-label">Input compounds</span>
            <div className="dd-select dd-select-static"><span>{formatCount(compounds.length)} ChEMBL compounds</span></div>
          </div>
          <div className="dd-field">
            <span className="dd-label">Model</span>
            <div className="dd-select dd-select-static"><span>{baselineStatus?.model || "Model status unavailable"}</span></div>
          </div>
          <button type="button" className="dd-btn dd-btn-primary" style={{ height: 46 }} onClick={runScreen} disabled={running || loading || !baselineStatus?.available || !selectedTarget || !compounds.length}><IconPlay /> {running ? "Loading..." : "Run screen"}</button>
        </div>
        <div className="dd-controls-foot">
          <span>Affinity scale: {affinityScale || davisMetrics?.affinity_scale || "Not reported"}. No additional compound filters are applied.</span>
          <span role={error || runError ? "alert" : undefined}>{error || runError || (running ? "Running model..." : elapsed ? `${elapsed} s` : "")}</span>
        </div>
      </section>

      {/* Results full width, model details side by side underneath: a two-column split left a
          large empty area beside the short results card and pushed the model cards off screen. */}
      <div className="dd-stack dd-mt16">
        <section className="dd-card dd-card-flush">
          <div className="dd-card-head" style={{ padding: "18px 20px 12px" }}>
            <span className="dd-card-title" style={{ display: "flex", alignItems: "center", gap: 10 }}>
              Ranked hits <span className="dd-chip dd-chip-teal">Predicted</span>
            </span>
            <span style={{ display: "flex", alignItems: "center", gap: 14 }}>
            <span className="dd-card-note">{formatCount(hits.filter((hit) => hit.valid && Number.isFinite(Number(hit.prediction))).length)} predictions / {elapsed ? `${elapsed} s` : "not run"}</span>
            <button type="button" className="dd-link" onClick={exportHits} disabled={!hits.length}>Export results CSV</button>
            </span>
          </div>
          <div className="dd-table-scroll" tabIndex={0} role="region" aria-label="Ranked hits table">
          <table className="dd-table">
            <thead>
              <tr>
                <th style={{ width: 28 }}>#</th><th>Compound</th><th>Predicted {affinityScale || davisMetrics?.affinity_scale || "affinity"}</th>
                <th>Confidence</th><th>Applicability domain</th>
              </tr>
            </thead>
            <tbody>
              {running ? <tr><td colSpan="5">Running model...</td></tr> : runError ? <tr><td colSpan="5">{runError}</td></tr> : hits.length ? hits.map((h) => (
                <tr key={h.n}>
                  <td className="is-id">{h.n}</td>
                  <td>
                    <span className="dd-cell-name"><span className="is-strong">{h.name}</span>{h.id && h.id !== h.name && <em>{h.id}</em>}</span>
                  </td>
                  <td>
                    <span style={{ display: "grid", gap: 3 }}>
                      <b style={{ fontSize: 12, color: "var(--dd-brand)", fontVariantNumeric: "tabular-nums" }}>{h.prediction}</b>
                      {h.uncertainty?.lower != null && <span className="dd-tiny">{formatScore(h.uncertainty.lower)}–{formatScore(h.uncertainty.upper)} ({Math.round((h.uncertainty.nominal_coverage || 0) * 100)}% calibrated interval)</span>}
                      {h.uncertainty?.status && <span className="dd-tiny">{h.uncertainty.status}</span>}
                    </span>
                  </td>
                  <td>{h.confidence}</td>
                  <td>{h.domain}</td>
                </tr>
              )) : <tr><td colSpan="5">Run the model to view predictions for these compounds.</td></tr>}
            </tbody>
          </table>
          </div>
          <div className="dd-table-foot">
            <span>Input compound records: {formatCount(compounds.length)} of {formatCount(stats?.compounds)}</span>
            <span>Predictions are exploratory model estimates, not measured pKd or clinical evidence.</span>
          </div>
        </section>

        <div className="dd-grid-2">
          <section className="dd-card">
            <div className="dd-card-head">
              <span className="dd-card-title">Prediction model</span>
              <span className="dd-chip dd-chip-teal">{baselineStatus?.available ? "Available" : "Unavailable"}</span>
            </div>
            <KV rows={[
              { k: "Model", v: baselineStatus?.model || "Not available" },
              { k: "Dataset", v: davisMetrics?.dataset || "DAVIS" },
              { k: "Affinity scale", v: davisMetrics?.affinity_scale || "Not reported" },
              { k: "Training rows", v: formatCount(davisMetrics?.usable_rows?.train) },
              { k: "Test split", v: davisMetrics?.split?.source || "Not reported" },
              { k: "Test concordance index", v: formatScore(davisMetrics?.test_metrics?.concordance_index) },
              { k: "Test RMSE", v: formatScore(davisMetrics?.test_metrics?.rmse) },
              { k: "Training compounds", v: formatCount(davisMetrics?.training_unique_compounds) },
              { k: "Training targets", v: formatCount(davisMetrics?.training_unique_proteins) },
            ]} />
          </section>

          <section className="dd-card">
            <div className="dd-card-head"><span className="dd-card-title">Model inputs and support</span></div>
            <KV rows={[
              { k: "Compound encoding", v: davisMetrics?.feature_spec?.compound || "Not reported" },
              { k: "Protein encoding", v: davisMetrics?.feature_spec?.target || "Not reported" },
              { k: "Interval calibration", v: davisMetrics?.uncertainty_calibration?.method || "Not reported" },
              { k: "Confidence basis", v: "Nearest-neighbor support compared with training-set thresholds" },
            ]} />
          </section>
        </div>
      </div>
    </>
  );
}

export default Screening;
