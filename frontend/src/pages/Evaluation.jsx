/* Model evaluation screen. Numbers are the real cold-protein results; wire them
   to your reports/protein_encoder_fair_comparison.md or an /api/metrics endpoint. */

import React from "react";
import { Stats, Bar, KV } from "../components/ui.jsx";

const MODELS = [
  { name: "RandomForest · 170 features", enc: "amino-acid composition", ci: "0.792", pct: 100, rmse: "0.769", margin: "+0.053", best: true },
  { name: "HistGradientBoosting", enc: "amino-acid composition", ci: "0.788", pct: 96, rmse: "0.761", margin: "+0.049" },
  { name: "RandomForest · 170 features", enc: "hashed 3-mer", ci: "0.774", pct: 79, rmse: "0.806", margin: "+0.035" },
  { name: "HistGradientBoosting", enc: "hashed 3-mer", ci: "0.765", pct: 69, rmse: "0.804", margin: "+0.026" },
  { name: "Ridge", enc: "hashed 3-mer", ci: "0.764", pct: 68, rmse: "0.826", margin: "+0.025" },
  { name: "Ridge", enc: "amino-acid composition", ci: "0.760", pct: 64, rmse: "0.831", margin: "+0.021" },
  { name: "per-drug mean", enc: "baseline", ci: "0.739", pct: 43, rmse: "0.848", margin: "0.000", base: true },
];

const TRIED = [
  {
    n: "1", title: "Protein encoder", verdict: "rejected",
    body: "Hashed 3-mer lifted Ridge by 0.004 CI but cost the tree models up to 0.023. Best overall stayed amino-acid composition.",
  },
  {
    n: "2", title: "Protein similarity", verdict: "explains it",
    body: "Mean nearest-neighbour cosine across the 303 cold training targets: 0.998 amino-acid against 0.762 for 3-mer. The new encoder separates proteins, the old one does not.",
  },
  {
    n: "3", title: "Model class", verdict: "kept",
    body: "RandomForest beats HistGradientBoosting and Ridge on the same features, so the served model moved to RandomForest with max_features=170.",
  },
];

function Evaluation() {
  return (
    <>
      <h1 className="dd-h1">Model evaluation</h1>
      <p className="dd-sub">Cold-protein benchmarks for the served ML stack, with baselines that show what AI / ML / DL choices actually bought.</p>

      <Stats items={[
        { value: "0.792", label: "Cold-protein CI" },
        { value: "+0.053", label: "Over per-drug baseline" },
        { value: "0.769", label: "RMSE in pKd" },
        { value: "25,772", label: "Training records" },
      ]} />

      <div className="dd-split">
        <section className="dd-card dd-card-flush">
          <div className="dd-card-head" style={{ padding: "18px 20px 12px" }}>
            <span className="dd-card-title">Baselines against the served model</span>
            <span className="dd-card-note">cold-protein split · 303 training targets</span>
          </div>
          <table className="dd-table">
            <thead>
              <tr>
                <th>Model</th><th>Protein encoding</th><th>CI</th>
                <th className="is-num">RMSE</th><th className="is-num">Margin</th>
              </tr>
            </thead>
            <tbody>
              {MODELS.map((m) => (
                <tr key={m.name + m.enc}>
                  <td className={m.best || m.base ? "is-strong" : ""}>{m.name}</td>
                  <td style={{ color: "var(--dd-mute)" }}>{m.enc}</td>
                  <td>
                    <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <b style={{ fontSize: 12, fontVariantNumeric: "tabular-nums", color: m.base ? "var(--dd-mute)" : "var(--dd-brand)" }}>{m.ci}</b>
                      <span className="dd-bar dd-bar-sm"><i style={{ width: `${m.pct}%` }} /></span>
                    </span>
                  </td>
                  <td className="is-num">{m.rmse}</td>
                  <td className="is-num" style={{ color: m.base ? "var(--dd-faint)" : "var(--dd-ink)" }}>{m.margin}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="dd-table-foot">
            <span>Sorted by cold-protein CI · Ridge alpha chosen on validation MSE</span>
            <span>R² 0.87</span>
          </div>
        </section>

        <div className="dd-stack">
          <section className="dd-card">
            <div className="dd-card-head"><span className="dd-card-title">The split</span></div>
            <KV rows={[
              { k: "Records", v: "25,772" },
              { k: "Compounds", v: "68" },
              { k: "Proteins", v: "379" },
              { k: "Cold proteins", v: "303" },
              { k: "pKd range", v: "5.0 – 10.8" },
            ]} />
            <p className="dd-tiny" style={{ marginTop: 12, marginBottom: 0 }}>
              Every metric is scored on proteins the model never saw, against a per-drug mean computed inside each protein.
            </p>
          </section>

          <section className="dd-card">
            <div className="dd-card-head"><span className="dd-card-title">What we tried</span></div>
            {TRIED.map((t) => (
              <div key={t.n} style={{ display: "flex", gap: 12, padding: "10px 0", borderBottom: "1px solid rgba(18,54,47,.06)" }}>
                <span style={{ flex: "0 0 20px", height: 20, borderRadius: 999, background: "var(--dd-brand-soft)", color: "var(--dd-brand)", display: "grid", placeItems: "center", fontSize: 9.5, fontWeight: 700 }}>{t.n}</span>
                <div>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <span style={{ fontSize: 11.5, fontWeight: 700, color: "var(--dd-ink)" }}>{t.title}</span>
                    <span className="dd-chip">{t.verdict}</span>
                  </div>
                  <div className="dd-tiny" style={{ marginTop: 4 }}>{t.body}</div>
                </div>
              </div>
            ))}
            <p className="dd-tiny" style={{ marginTop: 12, marginBottom: 0 }}>
              The ceiling is the 68 compounds, not the protein representation. More compounds is the next lever.
            </p>
          </section>
        </div>
      </div>
    </>
  );
}

export default Evaluation;
