import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api.js";
import { useI18n } from "../i18n.jsx";

const formatNumber = (value, language) =>
  value == null ? "—" : Number(value).toLocaleString(language === "ar" ? "ar" : "en-US");

const formatIqr = (value) => value == null ? "—" : Number(value).toFixed(3);

export default function TargetReport() {
  const { id } = useParams();
  const { language, t } = useI18n();
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const [shareMessage, setShareMessage] = useState("");
  const arabic = language === "ar";

  useEffect(() => {
    setReport(null);
    setError("");
    api.targetReport(id, arabic ? "ar" : "en")
      .then(setReport)
      .catch((requestError) => setError(requestError.message || t("reportError")));
  }, [id, arabic]);

  const copyReportLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setShareMessage(t("reportLinkCopied"));
    } catch {
      setShareMessage(t("reportLinkCopyFailed"));
    }
  };

  if (error) {
    return <main className="page"><div className="wrap"><p className="err">{error}</p></div></main>;
  }
  if (!report) {
    return <main className="page"><div className="wrap"><p>{t("reportLoading")}</p></div></main>;
  }

  const { target, quality, data_gaps: gaps, provenance } = report;
  const levelLabels = {
    high: t("reportHigh"),
    medium: t("reportMedium"),
    low: t("reportLow"),
  };

  return (
    <main className="page target-report-page" dir={arabic ? "rtl" : "ltr"} lang={arabic ? "ar" : "en"}>
      <div className="wrap">
        <header className="target-report-heading">
          <div>
            <span className="detail-eyebrow">{t("reportResearchOnly")}</span>
            <h1>{t("targetReportTitle")}</h1>
            <p>{target.name} · <bdi>{target.chembl_id}</bdi></p>
          </div>
          <div className="report-actions">
            <Link className="btn ghost" to={`/proteins/${encodeURIComponent(target.chembl_id)}`}>
              {t("reportBack")}
            </Link>
            <button type="button" className="btn ghost" onClick={() => window.print()}>
              {t("reportPrint")}
            </button>
            <button type="button" className="btn ghost" onClick={copyReportLink}>
              {t("reportCopyLink")}
            </button>
            {shareMessage && <span role="status" className="report-share-status">{shareMessage}</span>}
          </div>
        </header>

        <section className="panel target-report-section">
          <h2>{t("targetSummary")}</h2>
          <div className="target-report-summary">
            <div><span>{t("reportName")}</span><b>{target.name}</b></div>
            <div><span>{t("reportOrganism")}</span><b>{target.organism || t("reportNoData")}</b></div>
            <div><span>{t("reportTargetType")}</span><b>{target.target_type || t("reportNoData")}</b></div>
            <div><span>ChEMBL</span><bdi>{target.chembl_id}</bdi></div>
            <div><span>UniProt</span><bdi>{target.uniprot_id || "—"}</bdi></div>
            <div><span>PDB</span><bdi>{target.pdb_id || "—"}</bdi></div>
            <div><span>{t("compoundsLabel")}</span><b>{formatNumber(target.compound_count, language)}</b></div>
            <div><span>{t("reportPchemblCompounds")}</span><b>{formatNumber(target.pchembl_compound_count, language)}</b></div>
            <div><span>{t("activities")}</span><b>{formatNumber(target.activity_count, language)}</b></div>
            <div><span>{t("reportPchemblActivities")}</span><b>{formatNumber(target.pchembl_activity_count, language)}</b></div>
          </div>
          <p className="note">{report.pchembl_scope_note}</p>
        </section>

        <section className="panel target-report-section">
          <h2>{t("targetStrongCompounds")}</h2>
          <p className="note">{report.pchembl_scope_note}</p>
          <div className="table-wrap target-report-table-wrap">
            <table className="target-report-table">
              <thead>
                <tr>
                  <th>{t("reportRank")}</th>
                  <th>{t("reportCompound")}</th>
                  <th>{t("reportPchembl")}</th>
                  <th>{t("reportScore")}</th>
                  <th>{t("reportMeasurements")}</th>
                  <th>{t("reportSources")}</th>
                  <th>{t("reportIqr")}</th>
                  <th>{t("reportOutliers")}</th>
                  <th>{t("reportFlags")}</th>
                </tr>
              </thead>
              <tbody>
                {report.top_compounds.length ? report.top_compounds.map((item) => {
                  const flags = [
                    item.single_measurement ? t("reportSingleMeasurement") : null,
                    item.source_unknown ? t("reportSourceUnknown") : null,
                    item.exceptional_single_value ? t("reportExceptionalSingleValue") : null,
                  ].filter(Boolean);
                  return (
                    <tr key={item.compound_chembl_id}>
                      <td>{formatNumber(item.rank, language)}</td>
                      <td>
                        <strong>{item.compound_name || item.compound_chembl_id}</strong>
                        <div className="mono">
                          {item.compound_chembl_id ? (
                            <a
                              href={`https://www.ebi.ac.uk/chembl/compound_report_card/${encodeURIComponent(item.compound_chembl_id)}/`}
                              target="_blank"
                              rel="noreferrer"
                            ><bdi>{item.compound_chembl_id}</bdi></a>
                          ) : <bdi>—</bdi>}
                        </div>
                      </td>
                      <td className="target-report-number">{Number(item.pchembl_value).toFixed(2)}</td>
                      <td>
                        {formatNumber(item.score, language)}
                        {item.level ? ` · ${levelLabels[item.level] || item.level}` : ""}
                      </td>
                      <td>{formatNumber(item.n_measurements, language)}</td>
                      <td>{formatNumber(item.n_sources, language)}</td>
                      <td className="target-report-number">{formatIqr(item.pchembl_iqr)}</td>
                      <td>{formatNumber(item.n_outliers, language)}</td>
                      <td>
                        {flags.length ? flags.join(" · ") : t("reportNoFlags")}
                        {item.exceptional_single_value && (
                          <small className="report-flag-reason">
                            {report.exceptional_single_value_reason}
                          </small>
                        )}
                      </td>
                    </tr>
                  );
                }) : (
                  <tr><td colSpan="9">{t("reportNoData")}</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel target-report-section">
          <h2>{t("targetEvidenceQuality")}</h2>
          <div className="target-report-summary">
            <div><span>{t("reportScoredPairs")}</span><b>{formatNumber(quality.total_scored_pairs, language)}</b></div>
            <div><span>{t("reportHigh")}</span><b>{formatNumber(quality.high, language)}</b></div>
            <div><span>{t("reportMedium")}</span><b>{formatNumber(quality.medium, language)}</b></div>
            <div><span>{t("reportLow")}</span><b>{formatNumber(quality.low, language)}</b></div>
            <div><span>{t("reportSingleShare")}</span><b>{formatNumber(quality.single_measurement_pairs, language)} · {quality.single_measurement_percentage}%</b></div>
            <div><span>{t("reportUnknownShare")}</span><b>{formatNumber(quality.source_unknown_pairs, language)} · {quality.source_unknown_percentage}%</b></div>
          </div>
        </section>

        <section className="panel target-report-section">
          <h2>{t("targetDataGaps")}</h2>
          <h3>{t("reportExceptionalSingles")}</h3>
          {gaps.exceptional_single_values.length ? (
            <ul>
              {gaps.exceptional_single_values.map((item) => (
                <li key={item.compound_chembl_id || item.compound_name}>
                  {item.compound_name || item.compound_chembl_id}{" "}
                  {item.compound_chembl_id && (
                    <>
                      (<a
                        href={`https://www.ebi.ac.uk/chembl/compound_report_card/${encodeURIComponent(item.compound_chembl_id)}/`}
                        target="_blank"
                        rel="noreferrer"
                      ><bdi>{item.compound_chembl_id}</bdi></a>)
                    </>
                  )} —
                  {" "}{t("reportPchembl")} {Number(item.pchembl_value).toFixed(2)};{" "}
                  {report.exceptional_single_value_reason}
                </li>
              ))}
            </ul>
          ) : <p>{t("reportNoData")}</p>}
          <p>
            <b>{t("reportYearRange")}:</b>{" "}
            {gaps.year_range ? `${gaps.year_range[0]}–${gaps.year_range[1]}` : t("reportNoData")}
          </p>
          <div>
            <b>{t("reportAssayTypes")}:</b>
            {gaps.assay_types.length ? (
              <ul>
                {gaps.assay_types.map((item) => (
                  <li key={item.type}>{item.type}: {formatNumber(item.count, language)}</li>
                ))}
              </ul>
            ) : <span> {t("reportNoData")}</span>}
          </div>
          {report.mutation_context_note && (
            <p className="target-report-context-note">{report.mutation_context_note}</p>
          )}
        </section>

        <section className="panel target-report-section">
          <h2>{t("targetLimitations")}</h2>
          <ul>{report.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
        </section>

        <section className="panel target-report-section target-report-provenance">
          <h2>{t("targetProvenance")}</h2>
          <div className="target-report-summary">
            <div><span>{t("reportGenerated")}</span><time dateTime={provenance.generated_at}>{new Date(provenance.generated_at).toLocaleString(arabic ? "ar" : "en-US", { timeZone: "UTC", timeZoneName: "short" })}</time></div>
            <div><span>{t("reportDataSource")}</span><b>{provenance.data_source}</b></div>
            <div><span>{t("reportRelease")}</span><b>{provenance.chembl_version || t("reportUnrecorded")}</b></div>
            <div><span>{t("reportDownloadDate")}</span><b>{provenance.chembl_download_date || t("reportUnrecorded")}</b></div>
            <div><span>{t("reportFormulaVersion")}</span><b>{provenance.evidence_confidence_formula_version}</b></div>
            <div>
              <span>{t("reportLicense")}</span>
              <a href={provenance.license_url} target="_blank" rel="noreferrer">
                {provenance.data_license}
              </a>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
