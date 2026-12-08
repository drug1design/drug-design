/* Drug Design — root. Wire `page` to your router and pass onNavigate. */

import React from "react";
import { Shell } from "./components/Shell.jsx";
import Overview from "./pages/Overview.jsx";
import Screening from "./pages/Screening.jsx";
import Targets from "./pages/Targets.jsx";
import Compounds from "./pages/Compounds.jsx";
import Bioactivity from "./pages/Bioactivity.jsx";
import Admet from "./pages/Admet.jsx";
import Evaluation from "./pages/Evaluation.jsx";
import ApiReference from "./pages/ApiReference.jsx";
import "./drug-design.css";

const PAGES = { overview: Overview, screening: Screening, targets: Targets, compounds: Compounds, bioactivity: Bioactivity, admet: Admet, evaluation: Evaluation, api: ApiReference };

export default function DrugDesignApp({ page = "overview", onNavigate = () => {} }) {
  const Current = PAGES[page] || Overview;
  return (
    <Shell page={page} onNavigate={onNavigate}>
      <Current onNavigate={onNavigate} />
    </Shell>
  );
}
