import { useI18n } from "../i18n.jsx";

const confidenceLabels = {
  high: "confidenceHigh",
  medium: "confidenceMedium",
  low: "confidenceLow",
};

export default function EvidenceConfidenceBadge({ confidence }) {
  const { t } = useI18n();

  if (!confidence) {
    return <span className="evidence-confidence-unavailable">{t("confidenceUnavailable")}</span>;
  }

  const label = t(confidenceLabels[confidence.level] || "confidenceUnavailable");
  const title = [
    `${t("confidenceMeasurements")}: ${confidence.n_measurements}`,
    `${t("confidenceSources")}: ${confidence.n_sources}`,
    `${t("confidenceRange")}: ${confidence.pchembl_min ?? "—"}–${confidence.pchembl_max ?? "—"}`,
    ...(confidence.reasons || []),
  ].join("\n");

  return (
    <span className="evidence-confidence-wrap">
      <details className={`evidence-confidence evidence-confidence-${confidence.level}`}>
        <summary className="evidence-confidence-badge" title={title}>
          <b>{confidence.score}/100</b>
          <span>{label}</span>
        </summary>
        {confidence.single_measurement && (
          <span className="single-measurement-badge">{t("confidenceSingleBadge")}</span>
        )}
        <div className="evidence-confidence-popover">
          <div className="evidence-confidence-stats">
            <span>{t("confidenceMeasurements")}: <b>{confidence.n_measurements}</b></span>
            <span>{t("confidenceSources")}: <b>{confidence.n_sources}</b></span>
            <span>
              {t("confidenceRange")}:{" "}
              <b>
                {confidence.pchembl_min != null && confidence.pchembl_max != null
                  ? `${confidence.pchembl_min.toFixed(2)}–${confidence.pchembl_max.toFixed(2)}`
                  : "—"}
              </b>
            </span>
          </div>
          <ul>
            {(confidence.reasons || []).map((reason, index) => <li key={`${index}-${reason}`}>{reason}</li>)}
          </ul>
        </div>
      </details>
      <div className="evidence-confidence-print">
        <b>{confidence.score}/100 · {label}</b>
        {confidence.single_measurement && <div>{t("confidenceSingleBadge")}</div>}
        <div>
          {t("confidenceMeasurements")}: {confidence.n_measurements};{" "}
          {t("confidenceSources")}: {confidence.n_sources};{" "}
          {t("confidenceRange")}: {confidence.pchembl_min ?? "—"}–{confidence.pchembl_max ?? "—"}
        </div>
        <ul>{(confidence.reasons || []).map((reason, index) => <li key={`${index}-${reason}`}>{reason}</li>)}</ul>
      </div>
    </span>
  );
}
