/* ADMET screen. Mock values; swap for POST /api/admet. */

import React, { useEffect, useState } from "react";
import { KV, Bar } from "../components/ui.jsx";
import { IconCheck } from "../components/Icons.jsx";
import { admet, fetchCompound, fetchCompounds } from "../api.js";

function Admet() {
  const [compound, setCompound] = useState(null);
  const [admetResult, setAdmetResult] = useState(null);
  const [loadingCompound, setLoadingCompound] = useState(true);
  const [predicting, setPredicting] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    fetchCompounds({ q: "Gefitinib", limit: 1 })
      .then(async (page) => {
        const first = page?.items?.[0];
        if (!first?.chembl_id) throw new Error("No compound is available.");
        return fetchCompound(first.chembl_id);
      })
      .then((item) => { if (active) setCompound(item); })
      .catch((err) => { if (active) setError(err.message || "Unable to load compound."); })
      .finally(() => { if (active) setLoadingCompound(false); });
    return () => { active = false; };
  }, []);
  const fmt = (value, digits = 1) => value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : "-";
  const runAdmet = async () => {
    if (!compound?.smiles) { setError("SMILES is not available for this compound."); return; }
    setPredicting(true); setError("");
    try { setAdmetResult(await admet(compound.smiles)); }
    catch (err) {
      setAdmetResult(null);
      if (!/feature_disabled|feature is not enabled|disabled/i.test(err.message || "")) {
        setError(err.message || "ADMET prediction is unavailable.");
      } else {
        setError("");
      }
    }
    finally { setPredicting(false); }
  };
  const predictions = Array.isArray(admetResult?.predictions) ? admetResult.predictions : [];
  const findPrediction = (key) => predictions.find((item) => String(item.endpoint || item.name || "").toLowerCase().includes(key));
  const lipinski = [
    { k: "Molecular weight", v: fmt(compound?.molecular_weight ?? compound?.lipinski?.molecular_weight), rule: "<= 500" },
    { k: "cLogP", v: fmt(compound?.logp ?? compound?.alogp ?? compound?.lipinski?.logp), rule: "<= 5" },
    { k: "H-bond donors", v: fmt(compound?.hbd ?? compound?.lipinski?.hbd, 0), rule: "<= 5" },
    { k: "H-bond acceptors", v: fmt(compound?.hba ?? compound?.lipinski?.hba, 0), rule: "<= 10" },
  ];
  const toxicity = [
    { k: "hERG inhibition", key: "herg" },
    { k: "Ames mutagenicity", key: "ames" },
    { k: "Hepatotoxicity", key: "hepato" },
  ].map((item) => {
    const prediction = findPrediction(item.key);
    const probability = prediction?.probability ?? prediction?.score ?? prediction?.value;
    const pct = probability != null && Number.isFinite(Number(probability)) ? Math.round(Number(probability) * (Number(probability) <= 1 ? 100 : 1)) : null;
    return { ...item, v: prediction?.label || prediction?.prediction || (pct == null ? "-" : `${pct}%`), pct, tone: "" };
  });
  return (
    <>
      <h1 className="dd-h1">ADMET and drug-likeness</h1>
      <p className="dd-sub">One compound in, its absorption, distribution, metabolism, excretion and toxicity out, with Lipinski's rule of five.</p>

      {error && <section className="dd-card">{error}</section>}
      <div className="dd-split" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 2.05fr)" }}>
        <div className="dd-stack">
          <section className="dd-card">
            <div className="dd-card-head"><span className="dd-section-label">Compound</span></div>
            <div style={{ border: "1px solid var(--dd-line)", borderRadius: 10, padding: "10px 12px", fontFamily: "ui-monospace, Menlo, monospace", fontSize: 10, lineHeight: 1.7, color: "var(--dd-ink-2)", wordBreak: "break-all" }}>
              {loadingCompound ? "Loading..." : compound?.smiles || "-"}
              <div style={{ color: "var(--dd-faint)", marginTop: 4 }}>InChIKey -</div>
            </div>
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 13, fontWeight: 700 }}>{compound?.name || "-"}</div>
              <div className="dd-tiny" style={{ marginTop: 3 }}>{compound?.chembl_id || "-"} / - / MW {fmt(compound?.molecular_weight ?? compound?.lipinski?.molecular_weight)}</div>
            </div>
            <button type="button" className="dd-btn dd-btn-primary dd-btn-block" style={{ marginTop: 14 }} onClick={runAdmet} disabled={predicting || loadingCompound}>{predicting ? "Loading..." : "Predict ADMET"}</button>
          </section>

          <section className="dd-card">
            <div className="dd-card-head">
              <span className="dd-card-title">Lipinski's rule of five</span>
              <span className="dd-chip dd-chip-teal">{compound?.lipinski?.passes === true ? "Drug-like" : "-"}</span>
            </div>
            {lipinski.map((r) => (
              <div className="dd-kv" key={r.k}>
                <dt>{r.k}</dt>
                <dd style={{ display: "flex", alignItems: "center", gap: 14 }}>
                  <span style={{ fontVariantNumeric: "tabular-nums" }}>{r.v}</span>
                  <span style={{ color: "var(--dd-faint)", fontWeight: 500, fontSize: 10.5 }}>{r.rule}</span>
                  <span style={{ color: "var(--dd-brand)", display: "grid", placeItems: "center" }}>{compound?.lipinski?.passes === true && <IconCheck />}</span>
                </dd>
              </div>
            ))}
            <div style={{ marginTop: 14 }}>
              <div className="dd-row-between" style={{ marginBottom: 7 }}>
                <span style={{ fontSize: 11.5, color: "var(--dd-mute)" }}>QED</span>
                <b style={{ fontSize: 12 }}>-</b>
              </div>
              <Bar pct={0} />
              <p className="dd-tiny" style={{ marginTop: 9 }}>
                Composite drug-likeness from 8 descriptors. Above 0.67 is typical of oral drugs; below 0.50 is flagged for review.
              </p>
            </div>
            <div className="dd-rule" />
            <div className="dd-row-between">
              <span style={{ fontSize: 11.5, color: "var(--dd-mute)" }}>Structure alerts</span>
              <b style={{ fontSize: 12 }}>-</b>
            </div>
            <p className="dd-tiny" style={{ marginTop: 6 }}>PAINS, Brenk and reactive groups checked on the SMILES.</p>
          </section>
        </div>

        <div className="dd-stack">
          <div className="dd-grid-2">
            <section className="dd-card">
              <div className="dd-card-head"><span className="dd-card-title">Absorption</span></div>
              <p className="dd-tiny" style={{ marginTop: -6, marginBottom: 8 }}>human intestinal absorption -</p>
              <KV rows={[
                { k: "Caco-2 Papp", v: "-" },
                { k: "Aqueous solubility", v: "-" },
                { k: "F (%)", v: "-" },
              ]} />
            </section>
            <section className="dd-card">
              <div className="dd-card-head"><span className="dd-card-title">Distribution</span></div>
              <p className="dd-tiny" style={{ marginTop: -6, marginBottom: 8 }}>plasma protein binding -</p>
              <KV rows={[
                { k: "BBB permeant", v: "-", tone: "is-muted" },
                { k: "VDss", v: "-" },
                { k: "PPB", v: "-" },
              ]} />
            </section>
            <section className="dd-card">
              <div className="dd-card-head"><span className="dd-card-title">Metabolism</span></div>
              <p className="dd-tiny" style={{ marginTop: -6, marginBottom: 8 }}>-</p>
              <KV rows={[
                { k: "CYP3A4", v: "-", tone: "is-muted" },
                { k: "CYP2D6", v: "-", tone: "is-muted" },
                { k: "Half-life", v: "-" },
              ]} />
            </section>
            <section className="dd-card">
              <div className="dd-card-head"><span className="dd-card-title">Excretion</span></div>
              <p className="dd-tiny" style={{ marginTop: -6, marginBottom: 8 }}>total clearance -</p>
              <KV rows={[
                { k: "Clearance", v: "-" },
                { k: "Renal fraction", v: "-" },
                { k: "t½", v: "-" },
              ]} />
            </section>
          </div>

          <section className="dd-card">
            <div className="dd-card-head">
              <span className="dd-card-title">Toxicity</span>
              <span className="dd-card-note">three endpoints screened on the same compound</span>
            </div>
            <div className="dd-grid-3">
              {toxicity.map((t) => (
                <div key={t.k}>
                  <div style={{ fontSize: 11.5, color: "var(--dd-mute)" }}>{t.k}</div>
                  <div style={{ fontSize: 13, fontWeight: 700, margin: "6px 0 8px", color: t.tone === "warn" ? "var(--dd-warn)" : "var(--dd-brand)" }}>{t.v}</div>
                  <Bar pct={t.pct ?? 0} warn={t.tone === "warn"} />
                  <div className="dd-row-between" style={{ marginTop: 6 }}>
                    <span className="dd-tiny">probability</span>
                    <span className="dd-tiny" style={{ fontVariantNumeric: "tabular-nums" }}>{t.pct == null ? "-" : (t.pct / 100).toFixed(2)}</span>
                  </div>
                </div>
              ))}
            </div>
            <p className="dd-tiny" style={{ marginTop: 14, marginBottom: 0 }}>
              {admetResult && "Predictions are model estimates from the SMILES only. Confirm experimentally before any assay decision."}
            </p>
          </section>
        </div>
      </div>
    </>
  );
}

export default Admet;
