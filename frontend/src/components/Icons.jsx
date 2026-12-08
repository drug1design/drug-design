/* Shared icons. Plain inline SVG, no icon library. */

import React from "react";

const S = { fill: "none", stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round" };

const IconGrid = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" {...S}>
    <rect x="3.5" y="3.5" width="7" height="7" rx="1.6" /><rect x="13.5" y="3.5" width="7" height="7" rx="1.6" />
    <rect x="3.5" y="13.5" width="7" height="7" rx="1.6" /><rect x="13.5" y="13.5" width="7" height="7" rx="1.6" />
  </svg>
);
const IconFunnel = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" {...S}><path d="M3.5 4.5h17l-6.5 7.6v6.2l-4 2.2v-8.4z" /></svg>
);
const IconTarget = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" {...S}><circle cx="12" cy="12" r="8.5" /><circle cx="12" cy="12" r="3.6" /><circle cx="12" cy="12" r=".7" fill="currentColor" /></svg>
);
const IconHex = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" {...S}><path d="M12 3.2l7.4 4.3v8.9L12 20.8 4.6 16.4V7.5z" /><circle cx="12" cy="12" r="2.2" /></svg>
);
const IconPulse = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" {...S}><path d="M2.8 12.5h4l2.4-6.4 4 13 2.6-6.6h5.4" /></svg>
);
const IconFlask = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" {...S}><path d="M9.2 3.2v5.4L4.4 17.6A2 2 0 0 0 6.1 20.6h11.8a2 2 0 0 0 1.7-3L14.8 8.6V3.2" /><path d="M8.2 3.2h7.6" /></svg>
);
const IconChart = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" {...S}><path d="M4 20V10.5M10 20V4.5M16 20v-7M22 20H2" /></svg>
);
const IconCode = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" {...S}><path d="M8.6 8.2L4 12.4l4.6 4.2M15.4 8.2L20 12.4l-4.6 4.2" /></svg>
);
const IconChevron = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" {...S}><path d="M9.5 5.5l7 6.5-7 6.5" /></svg>
);
const IconSearch = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" {...S}><circle cx="10.8" cy="10.8" r="6.6" /><path d="M15.8 15.8l4.2 4.2" /></svg>
);
const IconCheck = () => (
  <svg width="12" height="12" viewBox="0 0 24 24" {...S} strokeWidth="2.4"><path d="M5 12.5l4.6 4.6L19 7" /></svg>
);
const IconPlay = () => (
  <svg width="11" height="11" viewBox="0 0 24 24" fill="currentColor" stroke="none"><path d="M7 4.6l12 7.4-12 7.4z" /></svg>
);

export {
  IconGrid, IconFunnel, IconTarget, IconHex, IconPulse,
  IconFlask, IconCode, IconChart, IconChevron, IconSearch, IconCheck, IconPlay,
};
