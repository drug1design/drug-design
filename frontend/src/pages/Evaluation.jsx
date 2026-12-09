/* Benchmark results served by the active baseline status endpoint. */

import React, { useEffect, useState } from "react";
import { Stats, KV } from "../components/ui.jsx";
import { IconChart, IconCode, IconGrid } from "../components/Icons.jsx";
import { fetchBaselineStatus } from "../api.js";

const formatMetric = (value, digits = 3) => (
  value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value))
    ? Number(value).toFixed(digits)
    : "Not reported"
);
const formatCount = (value) => (
  value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value))
    ? Number(value).toLocaleString("en-US")
    : "Not reported"
);

function Evaluation() {
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    fetchBaselineStatus()
      .then((result) => { if (active) setStatus(result); })
      .catch((err) => { if (active) setError(err.message || "Unable to load benchmark results."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const datasets = Object.entries(status?.datasets || {});
  const davis = status?.datasets?.davis;

  return (
    <>
      <header className="dd-card dd-page-head">
        <h1 className="dd-h1">Baseline model evaluation</h1>
        <p className="dd-sub">Metrics are loaded from the backend's benchmark manifest. Each dataset's split and affinity scale are shown with its results.</p>
      </header>

      <Stats items={[
        { value: loading ? "Loading..." : formatMetric(davis?.test_metrics?.concordance_index), label: "DAVIS test concordance index", icon: <IconChart /> },
        { value: loading ? "Loading..." : formatMetric(davis?.test_metrics?.rmse), label: "DAVIS test RMSE", icon: <IconChart /> },
        { value: loading ? "Loading..." : formatCount(davis?.usable_rows?.train), label: "DAVIS training rows", icon: <IconGrid /> },
        { value: loading ? "Loading..." : status?.model || "Unavailable", label: "Baseline model", icon: <IconCode /> },
      ]} />

      {error && <section className="dd-card dd-mt16" role="alert">{error}</section>}
      {!error && status && !status.available && <section className="dd-card dd-mt16">The benchmark manifest reports no available baseline results.</section>}
      <div className="dd-stack dd-mt16">
        <section className="dd-card dd-card-flush">
          <div className="dd-card-head" style={{ padding: "18px 20px 12px" }}>
            <span className="dd-card-title">Reported dataset test metrics</span>
            <span className="dd-card-note">trained {status?.trained_on || "date not reported"}</span>
          </div>
          <div className="dd-table-scroll" tabIndex={0} role="region" aria-label="Dataset test metrics table">
          <table className="dd-table">
            <thead>
              <tr>
                <th>Dataset</th><th>Affinity scale</th><th>Test split</th>
                <th className="is-num">Concordance index</th><th className="is-num">RMSE</th>
                <th className="is-num">Training compounds</th><th className="is-num">Training targets</th>
              </tr>
            </thead>
            <tbody>
              {loading ? <tr><td colSpan="7">Loading benchmark results...</td></tr> : datasets.map(([key, dataset]) => (
                <tr key={key}>
                  <td className="is-strong">{dataset.dataset || key}</td>
                  <td>{dataset.affinity_scale || "Not reported"}</td>
                  <td>{dataset.split?.source || "Not reported"}</td>
                  <td className="is-num">{formatMetric(dataset.test_metrics?.concordance_index)}</td>
                  <td className="is-num">{formatMetric(dataset.test_metrics?.rmse)}</td>
                  <td className="is-num">{formatCount(dataset.training_unique_compounds)}</td>
                  <td className="is-num">{formatCount(dataset.training_unique_proteins)}</td>
                </tr>
              ))}
              {!loading && !error && !datasets.length && <tr><td colSpan="7">No dataset metrics are available.</td></tr>}
            </tbody>
          </table>
          </div>
          <div className="dd-table-foot">
            <span>Metrics and split descriptions come from the backend benchmark status.</span>
            {status?.tdc_source && <a href={status.tdc_source} target="_blank" rel="noreferrer">Training data source</a>}
          </div>
        </section>

        <section className="dd-card">
          <div className="dd-card-head"><span className="dd-card-title">DAVIS model configuration</span></div>
          <KV rows={[
            { k: "Model", v: status?.model || "Not reported" },
            { k: "Affinity scale", v: davis?.affinity_scale || "Not reported" },
            { k: "Training rows", v: formatCount(davis?.usable_rows?.train) },
            { k: "Validation rows", v: formatCount(davis?.usable_rows?.valid) },
            { k: "Test rows", v: formatCount(davis?.usable_rows?.test) },
            { k: "Test split", v: davis?.split?.source || "Not reported" },
            { k: "Uncertainty calibration", v: davis?.uncertainty_calibration?.method || "Not reported" },
          ]} />
          {status?.tdc_dataset_docs && <p className="dd-tiny" style={{ marginBottom: 0 }}><a href={status.tdc_dataset_docs} target="_blank" rel="noreferrer">Dataset documentation</a></p>}
        </section>
      </div>
    </>
  );
}

export default Evaluation;
