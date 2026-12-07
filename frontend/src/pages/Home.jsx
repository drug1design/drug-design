import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api.js";
import { LiquidGlassButton } from "../components/ui/LiquidGlassButton.jsx";
import HeroVideoPanel from "../components/HeroVideoPanel.jsx";
import { useI18n } from "../i18n.jsx";

const fmt = (n) => n == null ? "—" : n.toLocaleString("en-US");
export default function Home() {
  const { t } = useI18n();
  const [stats, setStats] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api.stats().then(setStats).catch(() => setError("Unable to connect to the research API.")); }, []);
  return <>
    <header className="hero"><div className="hero-inner"><div className="hero-grid">
      <div className="hero-copy"><div className="kicker"><span className="kicker-dot"/> Drug discovery workspace · ChEMBL data</div>
        <h1>From target selection to evidence-backed candidates.</h1>
        <p>Explore targets, predict compound binding, rank candidates with uncertainty, and trace each result to its evidence.</p>
        <div className="hero-actions"><LiquidGlassButton as={Link} to="/proteins" className="hero-primary">Choose a target <span aria-hidden="true">→</span></LiquidGlassButton><LiquidGlassButton as={Link} to="/predict" className="hero-secondary">Open Screening</LiquidGlassButton></div>
      </div>
      <div className="hero-media-column">
        <HeroVideoPanel />
        <div className="technology-card about-card"><div className="tech-card-head"><span>About the platform</span><span>Drug Design</span></div>
          <h2>Drug Design Using Machine Learning</h2><p>Virtual screening and optimization of drug candidates against protein targets, with interpretable evidence at every step.</p>
          <div className="about-meta"><span>DTI · ADMET · Ranking</span><b>ChEMBL source</b></div>
        </div>
      </div>
    </div><div className="stats">
      <div className="stat"><b className="num">{fmt(stats?.proteins)}</b><span>Target proteins</span></div><div className="stat"><b className="num">{fmt(stats?.compounds)}</b><span>Unique compounds</span></div><div className="stat"><b className="num">{fmt(stats?.activities)}</b><span>Bioactivity records</span></div><div className="stat"><b className="num">{fmt(stats?.activities_with_pchembl)}</b><span>Records with pChEMBL</span></div>
    </div>{error && <p className="err" style={{marginTop:16}}>{error}</p>}</div></header>
    <main className="page"><div className="wrap"><div className="section-head"><div><span>Platform</span><h2>Connected discovery modules</h2></div><div className="dataset-status"><span/> ChEMBL source release/date not recorded</div></div>
      <div className="grid-3">
        <article className="card"><span className="card-index">01</span><h3>Targets, compounds, and evidence</h3><p>Search and browse ChEMBL data, inspect a target structure, and trace activities to their source records.</p></article>
        <article className="card"><span className="card-index">02</span><h3>Predictive screening</h3><p>Baseline: RDKit Morgan fingerprints with Random Forest on a shared split. PyTorch DTI models must beat it clearly before release.</p></article>
        <article className="card"><span className="card-index">03</span><h3>ADMET and explainable ranking</h3><p>Use RDKit descriptors and Lipinski rules with published ADMET predictors; combine drug-likeness and predicted affinity with uncertainty.</p></article>
      </div>
      <section className="panel roadmap-panel"><h2>Evaluation plan</h2><p>Train and evaluate on TDC Davis, KIBA, and BindingDB published splits, then report cold-target and cold-compound performance and its drop. Predictions outside the applicability domain return low confidence. Each result includes uncertainty, ranking rationale, and supporting evidence.</p></section>
      <section className="panel roadmap-panel"><h2>Research source</h2><p>ChEMBL source release and extraction date are not recorded for the loaded database · CC BY-SA 3.0.</p><p>{t("evidenceDescription")}</p></section>
    </div></main>
  </>;
}
