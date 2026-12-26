import React, { useState } from "react";
import { IconChevron } from "../components/Icons.jsx";
import { BASE } from "../api.js";

const ENDPOINTS = [
  { path: "/health", title: "Health", description: "Current API health status." },
  { path: "/stats", title: "Dataset statistics", description: "Counts from the configured local dataset." },
  { path: "/model/status", title: "Served model status", description: "Availability and evaluation metadata for the active DTI model." },
  { path: "/baseline/status", title: "Baseline model status", description: "Available affinity datasets and benchmark metadata." },
  { path: "/activity/status", title: "Activity classifier status", description: "Availability and holdout metrics for the measured-label activity classifier." },
  { path: "/proteins?limit=5", title: "Protein targets", description: "First five protein targets and their linked PDB identifiers." },
  { path: "/compounds?limit=5", title: "Compounds", description: "First five compound records with available ChEMBL properties." },
  { path: "/activities?limit=5", title: "Bioactivity records", description: "First five measured activity records." },
];

function ApiReference() {
  const [selected, setSelected] = useState(0);
  const [response, setResponse] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const endpoint = ENDPOINTS[selected];

  const runRequest = async () => {
    setLoading(true);
    setError("");
    setResponse(null);
    try {
      const result = await fetch(`${BASE.replace(/\/$/, "")}${endpoint.path}`);
      const text = await result.text();
      let body;
      try { body = text ? JSON.parse(text) : null; } catch { body = text; }
      setResponse({ status: result.status, body });
    } catch (err) {
      setError(err.message || "Request failed.");
    } finally {
      setLoading(false);
    }
  };

  const selectEndpoint = (index) => {
    setSelected(index);
    setResponse(null);
    setError("");
  };

  return (
    <>
      <header className="dd-card dd-page-head">
        <h1 className="dd-h1">Live API explorer</h1>
        <p className="dd-sub">Select a read endpoint and run it against the API configured for this application. Responses below are fetched live, not example payloads.</p>
      </header>

      <div className="dd-split dd-mt16" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.02fr)" }}>
        <div className="dd-stack">
          {ENDPOINTS.map((item, index) => (
            <button
              type="button"
              key={item.path}
              className={"dd-endpoint" + (selected === index ? " is-selected" : "")}
              onClick={() => selectEndpoint(index)}
            >
              <span className="dd-method is-get">GET</span>
              <span>
                <span className="dd-endpoint-path">{BASE.replace(/\/$/, "")}{item.path}</span>
                <span className="dd-endpoint-desc">{item.description}</span>
              </span>
              <IconChevron />
            </button>
          ))}
        </div>

        <section className="dd-code">
          <div className="dd-code-head">
            <span className="dd-endpoint-path">GET {BASE.replace(/\/$/, "")}{endpoint.path}</span>
            <span className={`dd-code-status ${response ? response.status >= 200 && response.status < 300 ? "is-success" : "is-error" : "is-pending"}`}>
              {loading ? "Requesting..." : response ? `HTTP ${response.status}` : "Not run"}
            </span>
          </div>
          <p className="dd-api-description">{endpoint.title}: {endpoint.description}</p>
          <button type="button" className="dd-btn dd-btn-primary" onClick={runRequest} disabled={loading}>
            {loading ? "Requesting..." : "Run GET request"}
          </button>
          {error && <p className="dd-api-error" role="alert">{error}</p>}
          {response && <pre>{JSON.stringify(response.body, null, 2)}</pre>}
          {!response && !error && !loading && <p className="dd-api-empty">No request has been run yet.</p>}
          <div className="dd-api-base"><b>Configured API base</b><code>{BASE}</code></div>
        </section>
      </div>
    </>
  );
}

export default ApiReference;
