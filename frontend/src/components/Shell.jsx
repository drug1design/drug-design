/* App shell: sidebar, breadcrumb bar, footer. */

import React from "react";
import { NetworkBackdrop } from "./Art.jsx";
import { IconGrid, IconFunnel, IconTarget, IconHex, IconPulse, IconFlask, IconChart, IconCode } from "./Icons.jsx";

const NAV = [
  { id: "overview", label: "Overview", icon: <IconGrid /> },
  { id: "screening", label: "Screening", icon: <IconFunnel /> },
  { id: "targets", label: "Targets", icon: <IconTarget /> },
  { id: "compounds", label: "Compounds", icon: <IconHex /> },
  { id: "bioactivity", label: "Bioactivity", icon: <IconPulse /> },
  { id: "admet", label: "ADMET", icon: <IconFlask /> },
  { id: "evaluation", label: "Evaluation", icon: <IconChart /> },
  { id: "api", label: "API", icon: <IconCode /> },
];


function Shell({ page, onNavigate, children }) {
  const current = NAV.find((n) => n.id === page) || NAV[0];
  return (
    <div className="dd-app">
      <NetworkBackdrop />
      <aside className="dd-sidebar">
        <div className="dd-logo">
          <div className="dd-logo-mark">DD</div>
          <div>
            <div className="dd-logo-name">Drug Design</div>
            <div className="dd-logo-sub">AI · ML · DL platform</div>
          </div>
        </div>
        <nav className="dd-nav">
          {NAV.map((item) => (
            <button
              key={item.id}
              type="button"
              className={"dd-nav-item" + (item.id === page ? " is-on" : "")}
              onClick={() => onNavigate(item.id)}
            >
              {item.icon}
              {item.label}
            </button>
          ))}
        </nav>
        <div className="dd-sidebar-foot">
          AI screening · ML baselines · DL models<br />
          ChEMBL 37 · UniProt · PDB · Research use only
        </div>
      </aside>

      <div className="dd-body">
        <header className="dd-topbar">
          <div className="dd-crumbs">
            <span>Workspace</span><i>/</i><b>{current.label}</b>
          </div>
          <div className="dd-top-tags" aria-label="Capability tags">
            <span>AI</span><span>ML</span><span>DL</span>
          </div>
          <button type="button" className="dd-lang">EN</button>
        </header>
        <div className="dd-page">{children}</div>
        <footer className="dd-footer">
          <span>Research use only, not for clinical decisions.</span>
          <span>Drug Design · AI / ML / DL · ChEMBL 37 · CC BY-SA 3.0</span>
        </footer>
      </div>
    </div>
  );
}

export { Shell, NAV };
