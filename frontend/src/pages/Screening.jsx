/* Screening screen. Mock hits; swap for POST /api/screen. */

import React, { useEffect, useState } from "react";
import { KV } from "../components/ui.jsx";
import { IconChevron, IconPlay } from "../components/Icons.jsx";
import { fetchCompounds, fetchModelStatus, fetchStats, fetchTarget, fetchTargets, screen } from "../api.js";

const SCORE_STEPS = [
  { n: 1, title: "Represent inputs", body: "Morgan fingerprints encode the compound; amino-acid composition encodes the target sequence." },
  { n: 2, title: "Predict affinity", body: "A RandomForest ML regressor trained on DAVIS estimates binding affinity for each pair." },
  { n: 3, title: "Check support", body: "Nearest-neighbor similarity flags queries outside the training applicability domain." },
  { n: 4, title: "Report uncertainty", body: "Calibrated intervals and high/medium/low labels come from model support, not clinical validation." },
];

const confidenceBar = (label) => {
  const key = String(label || "").toLowerCase();
  if (key === "high") return 92;
  if (key === "medium") return 62;
  if (key === "low") return 28;
  return 0;
};

function Screening() {
  const [targets, setTargets] = useState([]);
  const [compounds, setCompounds] = useState([]);
  const [stats, setStats] = useState(null);
  const [modelStatus, setModelStatus] = useState(null);
  const [targetIndex, setTargetIndex] = useState(0);
  const [hits, setHits] = useState([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [runError, setRunError] = useState("");
  const [elapsed, setElapsed] = useState(null);
  useEffect(() => {
    let active = true;
    (async () => {
      const [nextStats, targetPage, compoundPage, status] = await Promise.all([
        fetchStats(), fetchTargets({ limit: 100, offset: 0 }), fetchCompounds({ limit: 50 }), fetchModelStatus(),
      ]);
      const allTargets = [...(targetPage?.items || [])];
      for (let offset = 100; offset < (targetPage?.total || 0); offset += 100) {
        const nextPage = await fetchTargets({ limit: 100, offset });
        allTargets.push(...(nextPage?.items || []));
      }
      if (active) {
        setStats(nextStats); setTargets(allTargets); setCompounds(compoundPage?.items || []); setModelStatus(status);
      }
    })()
      .catch((err) => { if (active) setError(err.message || "Unable to load screening data."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const selectedTarget = targets[targetIndex] || null;
  const formatCount = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toLocaleString("en-US") : "-";
  const formatScore = (value) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toFixed(2) : "-";
  const runScreen = async () => {
    if (!selectedTarget) { setRunError("No target is available."); return; }
    setRunning(true); setRunError(""); setElapsed(null);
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
      const maxPrediction = Math.max(0, ...items.map((item) => Number(item.prediction)).filter(Number.isFinite));
      setHits(items.map((item, index) => {
        const compound = compounds.find((candidate) => candidate.smiles === item.input);
        const prediction = Number(item.prediction);
        const hasPrediction = Number.isFinite(prediction);
        return {
          n: index + 1,
          name: compound?.name || "-",
          id: compound?.chembl_id || "-",
          p: formatScore(item.prediction),
          uncertainty: item.uncertainty,
          pct: hasPrediction && maxPrediction > 0 ? Math.max(8, Math.round((prediction / maxPrediction) * 100)) : 0,
          dg: "-",
          qed: formatScore(compound?.qed),
          conf: item.confidence || (item.valid === false ? "invalid" : "-"),
          cbar: confidenceBar(item.confidence),
          ev: item.applicability_domain?.status === "outside" ? "OOD" : item.valid === false ? "parse err" : "-",
        };
      }));
      setElapsed(((Date.now() - started) / 1000).toFixed(2));
    } catch (err) { setHits([]); setRunError(err.message || "Screening request failed."); }
    finally { setRunning(false); }
  };
  return (
    <>
      <h1 className="dd-h1">Screen a library against a target</h1>
      <p className="dd-sub">Run the served ML affinity model on a protein target and compound library, then rank hits with calibrated confidence.</p>

      <section className="dd-card dd-mt24">
        <div className="dd-controls">
          <div className="dd-field">
            <span className="dd-label">Target</span>
            <button type="button" className="dd-select" onClick={() => setTargetIndex((index) => targets.length ? (index + 1) % targets.length : 0)}>
              <span className="dd-select-main"><b>{loading ? "Loading..." : selectedTarget?.name || selectedTarget?.chembl_id || "-"}</b><span>{selectedTarget?.uniprot_id || selectedTarget?.target_type || "-"}</span></span>
              <IconChevron />
            </button>
          </div>
          <div className="dd-field">
            <span className="dd-label">Library</span>
            <button type="button" className="dd-select">
              <span className="dd-select-main"><b>ChEMBL 37</b><span>{formatCount(stats?.compounds)} compounds</span></span>
              <IconChevron />
            </button>
          </div>
          <div className="dd-field">
            <span className="dd-label">Model</span>
            <button type="button" className="dd-select">
              <span className="dd-select-main"><b>{modelStatus?.type || "-"}</b></span>
              <IconChevron />
            </button>
          </div>
          <button type="button" className="dd-btn dd-btn-primary" style={{ height: 46 }} onClick={runScreen} disabled={running || loading}><IconPlay /> {running ? "Loading..." : "Run screen"}</button>
        </div>
        <div className="dd-controls-foot">
          <span>Pre-filter: pChEMBL ≥ 5 · heavy atoms ≤ 50 · PAINS excluded</span>
          <span>{error || runError || (running ? "Loading..." : elapsed ? `${elapsed} s` : "-")}</span>
        </div>
      </section>

      <div className="dd-split">
        <section className="dd-card dd-card-flush">
          <div className="dd-card-head" style={{ padding: "18px 20px 12px" }}>
            <span className="dd-card-title" style={{ display: "flex", alignItems: "center", gap: 10 }}>
              Ranked hits <span className="dd-chip dd-chip-teal">Predicted</span>
            </span>
            <span style={{ display: "flex", alignItems: "center", gap: 14 }}>
              <span className="dd-card-note">{formatCount(hits.length)} scored / {elapsed ? `${elapsed} s` : "-"}</span>
              <button type="button" className="dd-link">Export CSV</button>
            </span>
          </div>
          <table className="dd-table">
            <thead>
              <tr>
                <th style={{ width: 28 }}>#</th><th>Compound</th><th>Predicted pChEMBL</th>
                <th className="is-num">ΔG</th><th className="is-num">QED</th><th>Confidence</th><th className="is-num">Evidence</th>
              </tr>
            </thead>
            <tbody>
              {running ? <tr><td colSpan="7">Loading...</td></tr> : runError ? <tr><td colSpan="7">{runError}</td></tr> : hits.length ? hits.map((h) => (
                <tr key={h.n}>
                  <td className="is-id">{h.n}</td>
                  <td>
                    <span className="dd-cell-name"><span className="is-strong">{h.name}</span><em>{h.id}</em></span>
                  </td>
                  <td>
                    <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <b style={{ fontSize: 12, color: "var(--dd-brand)", fontVariantNumeric: "tabular-nums" }}>{h.p === "-" ? "-" : `${h.p} [${formatScore(h.uncertainty?.lower)}-${formatScore(h.uncertainty?.upper)}]`}</b>
                      <span className="dd-bar dd-bar-sm"><i style={{ width: `${h.pct}%` }} /></span>
                    </span>
                  </td>
                  <td className="is-num">{h.dg}</td>
                  <td className="is-num">{h.qed}</td>
                  <td>
                    <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <span style={{ fontVariantNumeric: "tabular-nums" }}>{h.conf}</span>
                      <span className="dd-bar dd-bar-sm"><i style={{ width: `${h.cbar}%` }} /></span>
                    </span>
                  </td>
                  <td className="is-num" style={{ color: "var(--dd-mute)" }}>{h.ev}</td>
                </tr>
              )) : <tr><td colSpan="7">-</td></tr>}
            </tbody>
          </table>
          <div className="dd-table-foot">
            <span>Showing {formatCount(hits.length)} of {formatCount(stats?.compounds)} sorted by predicted pChEMBL</span>
            <span>Page 1 of {stats?.compounds ? Math.ceil(stats.compounds / 7).toLocaleString("en-US") : "-"}</span>
          </div>
        </section>

        <div className="dd-stack">
          <section className="dd-card">
            <div className="dd-card-head">
              <span className="dd-card-title">Prediction model</span>
              <span className="dd-chip dd-chip-teal">{modelStatus?.available ? "ML served" : "Fallback"}</span>
            </div>
            <KV rows={[
              { k: "Model", v: modelStatus?.type || "-" },
              { k: "Stack", v: "AI screening · classical ML" },
              { k: "Inputs", v: "SMILES + protein sequence" },
              { k: "Training set", v: formatCount(modelStatus?.served_model_metrics?.training?.training_rows) },
              { k: "Cold-protein CI", v: formatScore(modelStatus?.cold_protein_ci) },
              { k: "Margin vs baseline", v: formatScore(modelStatus?.margin) },
              { k: "Cold-protein RMSE", v: formatScore(modelStatus?.served_model_metrics?.test_metrics?.cold_protein?.rmse) },
            ]} />
          </section>

          <section className="dd-card">
            <div className="dd-card-head"><span className="dd-card-title">How the score is built</span></div>
            {SCORE_STEPS.map((s) => (
              <div key={s.n} style={{ display: "flex", gap: 12, padding: "9px 0" }}>
                <span style={{ flex: "0 0 20px", height: 20, borderRadius: 999, background: "var(--dd-brand-soft)", color: "var(--dd-brand)", display: "grid", placeItems: "center", fontSize: 9.5, fontWeight: 700 }}>{s.n}</span>
                <div>
                  <div style={{ fontSize: 11.5, fontWeight: 700, color: "var(--dd-ink)" }}>{s.title}</div>
                  <div className="dd-tiny">{s.body}</div>
                </div>
              </div>
            ))}
            <div className="dd-rule" />
            <p className="dd-tiny" style={{ margin: 0 }}>Evidence = measured ChEMBL assays for this compound–target pair.</p>
          </section>
        </div>
      </div>
    </>
  );
}

export default Screening;
