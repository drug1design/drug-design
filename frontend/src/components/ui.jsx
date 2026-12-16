/* Small shared building blocks. */

import React from "react";
import { IconChevron } from "./Icons.jsx";

/* Stat cards. `icon` is optional. The arrow appears only when the card opens a page:
   pass `onOpen` together with `openLabel`, the button's accessible name. */
const Stats = ({ items }) => (
  <div className="dd-stats">
    {items.map((s) => (
      <div className="dd-stat" key={s.label}>
        {s.icon && <span className="dd-stat-icon" aria-hidden="true">{s.icon}</span>}
        <span className="dd-stat-text"><b>{s.value}</b><span>{s.label}</span></span>
        {s.onOpen && (
          <button type="button" className="dd-stat-open" onClick={s.onOpen} aria-label={s.openLabel}>
            <IconChevron />
          </button>
        )}
      </div>
    ))}
  </div>
);

/* Rendered 3D stat icon, cut from the approved dashboard mock-up. Decorative: the stat's
   label already names it, and the wrapper is aria-hidden. */
const STAT_ART = ["protein", "capsule", "bars", "molecule"];
const StatArt = ({ name }) => (
  STAT_ART.includes(name) ? <img className="dd-stat-art" src={`/img/stat-${name}.png`} alt="" width="76" height="76" /> : null
);

const Bar = ({ pct, warn }) => (
  <div className={"dd-bar" + (warn ? " dd-bar-warn" : "")}><i style={{ width: `${pct}%` }} /></div>
);

const KV = ({ rows }) => (
  <dl style={{ margin: 0 }}>
    {rows.map((row) => (
      <div className="dd-kv" key={row.k}>
        <dt>{row.k}</dt>
        <dd className={row.tone || ""}>{row.v}</dd>
      </div>
    ))}
  </dl>
);

/* Measurement-type badge. Shows the API text exactly as returned. All types currently share
   one blue style; the per-type class stays so a type can get its own colour again in CSS. */
const ASSAY_BADGE_TONES = {
  ic50: "ic50", ki: "ki", kd: "kd", ec50: "ec50", ed50: "ed50",
  gi50: "gi50", potency: "potency", inhibition: "inhibition",
};
const AssayBadge = ({ type }) => (
  <span className={`dd-badge dd-badge-${ASSAY_BADGE_TONES[String(type).toLowerCase()] || "other"}`}>{type}</span>
);

/* One symbol for a value the API did not return, in every table. Screen readers hear
   "Not available" instead of "dash"; the title gives the same words on hover. */
const MISSING_LABEL = "Not available";
const Missing = () => (
  <span className="dd-missing" title={MISSING_LABEL}>
    <span aria-hidden="true">—</span>
    <span className="dd-sr-only">{MISSING_LABEL}</span>
  </span>
);
/* The page formatters return "-" when a value is absent. Only that exact placeholder (or
   nothing at all) becomes <Missing />; real values, including negatives like "-0.3", pass through. */
const orMissing = (text) => (text === "-" || text === null || text === undefined || text === "" ? <Missing /> : text);

/* "Rows per page" picker for the paginated lists. The first option is the page's own default. */
const PageSizeSelect = ({ value, options, onChange, label = "Rows per page", disabled = false }) => (
  <label className="dd-page-size">
    <span>{label}</span>
    <select value={value} onChange={(event) => onChange(Number(event.target.value))} disabled={disabled}>
      {options.map((size) => <option key={size} value={size}>{size}</option>)}
    </select>
  </label>
);

export { Stats, StatArt, Bar, KV, AssayBadge, Missing, orMissing, PageSizeSelect };
