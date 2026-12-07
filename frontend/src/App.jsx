import { Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import Home from "./pages/Home.jsx";
import Compounds from "./pages/Compounds.jsx";
import CompoundDetail from "./pages/CompoundDetail.jsx";
import Proteins from "./pages/Proteins.jsx";
import ProteinDetail from "./pages/ProteinDetail.jsx";
import TargetReport from "./pages/TargetReport.jsx";
import Activities from "./pages/Activities.jsx";
import Predict from "./pages/Predict.jsx";
import Evidence from "./pages/Evidence.jsx";
import Account from "./pages/Account.jsx";
import { LANGUAGES, useI18n } from "./i18n.jsx";
import ResearchFooter from "./components/ResearchFooter.jsx";
import IntroSequence from "./components/IntroSequence.jsx";

export default function App() {
  const { language, setLanguage, t } = useI18n();
  const [activeView, setActiveView] = useState("overview");
  const [isLive, setIsLive] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const isDetailRoute =
    location.pathname === "/account" ||
    location.pathname.startsWith("/compounds/") ||
    location.pathname.startsWith("/proteins/") ||
    location.pathname.startsWith("/report/target/");

  const openView = (view) => {
    setActiveView(view);
    const viewPaths = {
      overview: "/",
      screening: "/predict",
      targets: "/proteins",
      compounds: "/compounds",
      bioactivity: "/activities",
      admet: "/admet",
      api: "/api",
    };
    if (view === "account" || isDetailRoute) navigate(viewPaths[view]);
  };

  const tabClass = (view) => activeView === view ? "active" : "";

  const tabs = [
    { id: "overview", label: t("overview"), icon: "overview" },
    { id: "screening", label: "Screening", icon: "prediction" },
    { id: "targets", label: t("targets"), icon: "targets" },
    { id: "compounds", label: t("compounds"), icon: "compounds" },
    { id: "bioactivity", label: t("bioactivity"), icon: "bioactivity" },
    { id: "admet", label: "ADMET", icon: "evidence" },
    { id: "api", label: "API", icon: "account" },
  ];

  const TabIcon = ({ name }) => {
    const common = { width: 18, height: 18, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.7, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };
    if (name === "overview") return <svg {...common}><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></svg>;
    if (name === "prediction") return <svg {...common}><circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/></svg>;
    if (name === "targets") return <svg {...common}><circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="8"/><path d="M12 2v3M22 12h-3M12 22v-3M2 12h3"/></svg>;
    if (name === "compounds") return <svg {...common}><path d="M9 3h6l3 5-3 5H9l-3-5 3-5Z"/><path d="M12 13v8M8 21h8"/></svg>;
    if (name === "bioactivity") return <svg {...common}><path d="M3 12h4l2-5 4 10 2-5h6"/></svg>;
    if (name === "account") return <svg {...common}><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>;
    return <svg {...common}><path d="M5 3h10l4 4v14H5z"/><path d="M15 3v5h4M8 12h8M8 16h8"/></svg>;
  };

  useEffect(() => {
    const directViews = {
      "/": "overview",
      "/predict": "screening",
      "/proteins": "targets",
      "/compounds": "compounds",
      "/activities": "bioactivity",
      "/admet": "admet",
      "/api": "api",
      "/evidence": "api",
    };
    if (directViews[location.pathname]) setActiveView(directViews[location.pathname]);
  }, [location.pathname]);

  useEffect(() => {
    let active = true;
    fetch("/health")
      .then((response) => response.ok ? response.json() : null)
      .then((data) => {
        if (active) setIsLive(data?.status === "ok");
      })
      .catch(() => {
        if (active) setIsLive(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const views = {
    overview: <Home />,
    screening: <Predict />,
    targets: <Proteins />,
    compounds: <Compounds />,
    bioactivity: <Activities />,
    admet: <section className="page"><div className="wrap"><div className="page-head"><div><h1>ADMET</h1><p>Drug-likeness descriptors and toxicity screening.</p></div></div><div className="grid-3"><article className="card"><h3>RDKit descriptors</h3><p>Molecular weight, hydrogen bond donors and acceptors, cLogP, and Lipinski rule of five.</p></article><article className="card"><h3>Published predictors</h3><p>Published ADMET models will provide endpoints beyond physicochemical descriptors. Each result will include uncertainty and applicability domain.</p></article><article className="card"><h3>Current coverage</h3><p>Tox21 screening is available as an optional model. Broader ADMET coverage is planned.</p></article></div></div></section>,
    api: <section className="page"><div className="wrap"><div className="page-head"><div><h1>API</h1><p>FastAPI services for target, compound, bioactivity, and screening workflows.</p></div></div><div className="panel"><h2>Developer access</h2><p>Interactive API documentation is served by the backend at <a href="/docs">/docs</a>.</p><p>Loaded ChEMBL release and extraction date are unrecorded in the database.</p></div></div></section>,
  };

  return (
    <>
    <IntroSequence />
    <div className="app">
      <nav className="nav">
        <button type="button" className="brand" onClick={() => openView("overview")}>
          <span>Drug Design</span>
          <small>Virtual screening workspace</small>
        </button>
        <div className="links">
          <button type="button" className={tabClass("overview")} onClick={() => openView("overview")}>{t("overview")}</button>
          <button type="button" className={tabClass("screening")} onClick={() => openView("screening")}>Screening</button>
          <button type="button" className={tabClass("targets")} onClick={() => openView("targets")}>{t("targets")}</button>
          <button type="button" className={tabClass("compounds")} onClick={() => openView("compounds")}>{t("compounds")}</button>
          <button type="button" className={tabClass("bioactivity")} onClick={() => openView("bioactivity")}>{t("bioactivity")}</button>
          <button type="button" className={tabClass("admet")} onClick={() => openView("admet")}>ADMET</button>
          <button type="button" className={tabClass("api")} onClick={() => openView("api")}>API</button>
        </div>
        <div className="nav-status">
          <span className={isLive ? "status-dot" : "status-dot status-off"} />
          <span>{isLive ? t("live") : t("offline")}</span>
          <select
            className="language-select"
            value={language}
            onChange={(event) => setLanguage(event.target.value)}
            aria-label="Language"
            title="Language"
          >
            {LANGUAGES.map((item) => (
              <option key={item.code} value={item.code}>{item.label}</option>
            ))}
          </select>
        </div>
      </nav>
      <aside className="side-taskbar" aria-label="Platform sections">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={tabClass(tab.id)}
            onClick={() => openView(tab.id)}
            aria-label={tab.label}
            title={tab.label}
          >
            <TabIcon name={tab.icon} />
            <span>{tab.label}</span>
          </button>
        ))}
      </aside>
      <main className="content-shell">
        {isDetailRoute ? (
          <Routes>
            <Route path="/compounds/:id" element={<CompoundDetail />} />
            <Route path="/proteins/:id" element={<ProteinDetail />} />
            <Route path="/report/target/:id" element={<TargetReport />} />
            <Route path="/account" element={<Account />} />
          </Routes>
        ) : (
          views[activeView]
        )}
      </main>
      <ResearchFooter />
    </div>
    </>
  );
}
