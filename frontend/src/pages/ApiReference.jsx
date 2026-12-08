import React, { useState } from "react";
import { IconChevron } from "../components/Icons.jsx";

const ENDPOINTS = [
  { method: "POST", path: "/api/baseline/predict", title: "ML screen", description: "Served RandomForest affinity predictions for SMILES + protein sequence", body: `{ "dataset": "davis", "target_sequence": "MKK...", "smiles": ["CCO", "CC(=O)Oc1ccccc1C(=O)O"] }` },
  { method: "GET", path: "/api/model/status", title: "Model status", description: "Availability and cold-protein metrics for the served AI / ML stack", body: `{ "available": true, "type": "Davis RandomForest DTI regressor", "cold_protein_ci": 0.783 }` },
  { method: "POST", path: "/api/predict", title: "Predict", description: "Rank compounds against a target", body: `{ "input_type": "protein", "value": "CHEMBL203", "top_n": 20 }` },
  { method: "POST", path: "/api/batch-predict", title: "/v1/screen", description: "Run a compound library against a target", body: `{ "compounds": ["CHEMBL25", "CHEMBL553"], "protein": "CHEMBL203", "top_n": 20 }` },
  { method: "POST", path: "/api/admet", title: "/v1/admet", description: "ADMET and Lipinski descriptors for a SMILES", body: `{ "smiles": "COc1ccccc1" }` },
  { method: "GET", path: "/api/proteins", title: "/v1/targets", description: "List the target index", body: `{ "total": 126, "limit": 20, "offset": 0, "items": [] }` },
  { method: "GET", path: "/api/proteins/{id}", title: "/v1/targets/{uniprot}", description: "One target with sequence metadata", body: `{ "chembl_id": "CHEMBL203", "uniprot_id": "P00533" }` },
  { method: "GET", path: "/api/compounds", title: "/v1/compounds/{chembl}", description: "One compound with descriptors", body: `{ "chembl_id": "CHEMBL25", "molecular_weight": 180.16 }` },
  { method: "GET", path: "/api/activities", title: "/v1/bioactivity", description: "Measured activity records", body: `{ "total": 100558, "limit": 20, "offset": 0, "items": [] }` },
];

function ApiReference() {
  const [selected, setSelected] = useState(0);
  const endpoint = ENDPOINTS[selected];
  return (
    <>
      <h1 className="dd-h1">API reference</h1>
      <p className="dd-sub">REST endpoints for targets, compounds, bioactivity, ML screening, model status and ADMET — JSON in, JSON out.</p>

      <div className="dd-split dd-mt24" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.02fr)" }}>
        <div className="dd-stack">
          {ENDPOINTS.map((item, index) => (
            <button
              type="button"
              key={`${item.method}-${item.path}`}
              className="dd-endpoint"
              onClick={() => setSelected(index)}
            >
              <span className={"dd-method" + (item.method === "GET" ? " is-get" : "")}>{item.method}</span>
              <span>
                <span className="dd-endpoint-path">{item.path}</span>
                <span className="dd-endpoint-desc">{item.description}</span>
              </span>
              <IconChevron />
            </button>
          ))}
        </div>

        <section className="dd-code">
          <div className="dd-code-head">
            <span className="dd-endpoint-path">{endpoint.method.toLowerCase()} {endpoint.path}</span>
            <span className="dd-code-status">200 OK</span>
          </div>
          <pre>{endpoint.body}</pre>
          <div style={{ borderTop: "1px solid rgba(255,255,255,.07)", padding: "14px 18px", color: "#9fb2ac", fontSize: 10 }}>
            <div><b style={{ color: "#dfe9e6" }}>Base URL</b><span style={{ float: "right" }}>http://127.0.0.1:8000</span></div>
            <div style={{ marginTop: 8 }}><b style={{ color: "#dfe9e6" }}>Rate limit</b><span style={{ float: "right" }}>120 requests / minute</span></div>
          </div>
        </section>
      </div>
    </>
  );
}

export default ApiReference;
