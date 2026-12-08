/* Small shared building blocks. */

import React from "react";

const Stats = ({ items }) => (
  <div className="dd-stats">
    {items.map((s) => (
      <div className="dd-stat" key={s.label}><b>{s.value}</b><span>{s.label}</span></div>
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
