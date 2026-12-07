const API = import.meta.env.VITE_API_URL || "";

async function get(path) {
  const res = await fetch(`${API}${path}`);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json();
}

async function authRequest(path, options = {}) {
  const res = await fetch(`${API}${path}`, {
    ...options,
    credentials: "include",
  });
  if (path === "/api/account/me" && res.status === 401) return null;
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      message = typeof body.detail === "string" ? body.detail : body.error || message;
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
    }
    throw new Error(message);
  }
  return res.json();
}

const authPost = (path, body) =>
  authRequest(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

const qs = (params) => {
  const s = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") s.set(k, String(v));
  });
  const out = s.toString();
  return out ? `?${out}` : "";
};

export const api = {
  baselineStatus: () => get("/api/baseline/status"),
  baselinePredict: async (request) => {
    const res = await fetch(`${API}/api/baseline/predict`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    if (!res.ok) {
      let message = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        message = typeof body.detail === "string" ? body.detail : message;
      } catch { /* use the HTTP status */ }
      throw new Error(message);
    }
    return res.json();
  },
  account: () => authRequest("/api/account/me"),
  register: (credentials) => authPost("/api/auth/register", credentials),
  login: (credentials) => authPost("/api/auth/login", credentials),
  logout: () => authPost("/api/auth/logout", {}),
  stats: () => get("/api/stats"),
  features: () => get("/api/features"),
  evidence: () => get("/api/evidence"),
  evidenceConfidence: (compoundId, targetId) =>
    get(`/api/evidence-confidence${qs({ compound_id: compoundId, target_id: targetId })}`),
  quality: () => get("/api/quality"),
  similar: (chemblId, limit = 10) => get(`/api/similar/${encodeURIComponent(chemblId)}?limit=${limit}`),
  compare: (compound, protein) => get(`/api/compare?${new URLSearchParams({ compound, protein })}`),
  compounds: (params) => get(`/api/compounds${qs(params)}`),
  compound: (id) => get(`/api/compounds/${id}`),
  proteins: (params) => get(`/api/proteins${qs(params)}`),
  protein: (id) => get(`/api/proteins/${id}`),
  topLigands: (id, limit = 20) => get(`/api/proteins/${id}/top-ligands?limit=${limit}`),
  targetReport: (id, lang = "en") =>
    get(`/api/report/target/${encodeURIComponent(id)}${qs({ lang })}`),
  activities: (params) => get(`/api/activities${qs(params)}`),
  predict: async (request) => {
    const res = await fetch(`${API}/api/predict`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(text || `HTTP ${res.status}`);
    }
    return res.json();
  },
  batchPredict: async (request) => {
    const res = await fetch(`${API}/api/batch-predict`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(text || `HTTP ${res.status}`);
    }
    return res.json();
  },
  admet: async (smiles) => {
    const res = await fetch(`${API}/api/admet`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ smiles }),
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(text || `HTTP ${res.status}`);
    }
    return res.json();
  },
};
