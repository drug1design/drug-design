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

export { Stats, Bar, KV };
