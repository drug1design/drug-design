/* App shell: sidebar, breadcrumb bar, footer. */

import React from "react";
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
      <div className="dd-background" aria-hidden="true">
        <span className="dd-background-wash dd-background-wash-one" />
        <span className="dd-background-wash dd-background-wash-two" />
        <span className="dd-background-wash dd-background-wash-three" />
        <span className="dd-background-grid" />
      </div>
      <aside className="dd-sidebar">
        <div className="dd-logo">
          <div className="dd-logo-mark">DD</div>
          <div>
            <div className="dd-logo-name">Drug Design</div>
            <div className="dd-logo-sub">Drug–target research</div>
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
          ChEMBL 37 · UniProt · RCSB PDB<br />
          Research use only
        </div>
      </aside>

      <div className="dd-body">
        <header className="dd-topbar">
          <div className="dd-crumbs">
            <span>Workspace</span><i>/</i><b>{current.label}</b>
          </div>
        </header>
        <div className="dd-page">{children}</div>
        <footer className="dd-footer">
          <span>Research use only, not for clinical decisions.</span>
          <span>Data: ChEMBL 37 · Structures: RCSB PDB</span>
        </footer>
      </div>
    </div>
  );
}

export { Shell, NAV };
