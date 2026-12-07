import { useEffect, useState } from "react";
import { api } from "../api.js";
import { useI18n } from "../i18n.jsx";

const fmt = (value) => (value ?? 0).toLocaleString("en-US");

export default function Evidence() {
  const { t } = useI18n();
  const [data, setData] = useState(null);
  const [quality, setQuality] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.evidence()
      .then(setData)
      .catch((e) => setError(e.message));
    api.quality().then(setQuality).catch(() => setQuality(null));
  }, []);

  if (error) return <main className="page"><div className="wrap"><p className="err">{error}</p></div></main>;
  if (!data) return <main className="page"><div className="wrap"><p>{t("loadingEvidence")}</p></div></main>;

  const dataset = data.dataset;
  const confidenceInfo = data.evidence_confidence;
  const confidenceConfig = confidenceInfo?.config;
  const confidenceCounts = confidenceInfo?.distribution;
  const agreementRanges = confidenceConfig?.agreement_max_ranges || [];
  const agreementIqrRanges = confidenceConfig?.agreement_iqr_max_ranges || [];
  const outlierIqrMultiplier = confidenceConfig?.agreement_outlier_iqr_multiplier;
  const measurementThresholds = confidenceConfig?.measurement_thresholds || {};
  const measurementPoints = confidenceConfig?.measurement_points || {};
  const sourceThresholds = confidenceConfig?.source_thresholds || {};
  const sourcePoints = confidenceConfig?.source_points || {};
  const confidenceLevels = confidenceConfig?.levels || {};

  return (
    <main className="page">
      <div className="wrap">
        <div className="page-head">
          <div>
            <span className="detail-eyebrow">{t("scientificTransparency")}</span>
            <h1>{t("evidenceTitle")}</h1>
            <p>{t("evidenceDescription")}</p>
          </div>
        </div>

        <section className="panel">
          <span className="detail-eyebrow">{t("datasetCoverage")}</span>
          <div className="provenance-line">
            <span>ChEMBL release: <b>{dataset.release || "Not available (not recorded)"}</b></span>
            <span>Download date: <b>{dataset.download_date || "Not available (not recorded)"}</b></span>
          </div>
          <div className="kv">
            <div><span>{t("proteins")}</span><b className="num">{fmt(dataset.proteins)}</b></div>
            <div><span>{t("compoundsLabel")}</span><b className="num">{fmt(dataset.compounds)}</b></div>
            <div><span>{t("activities")}</span><b className="num">{fmt(dataset.activities)}</b></div>
            <div><span>{t("pchembl")}</span><b className="num">{fmt(dataset.activities_with_pchembl)}</b></div>
            <div><span>{t("pchemblCoverage")}</span><b className="num">{(dataset.pchembl_coverage * 100).toFixed(1)}%</b></div>
            <div><span>{t("organisms")}</span><b className="num">{fmt(dataset.organism_coverage)}</b></div>
          </div>
        </section>

        {confidenceConfig && confidenceCounts && (
          <section className="panel" style={{ marginTop: 12 }}>
            <h2>{t("confidenceTitle")}</h2>
            <p className="note">{t("confidenceDescription")}</p>
            <p className="note">{t("confidenceEquation")}</p>
            <div className="quality-list">
              <div><span>{t("confidenceHigh")} ≥ {confidenceLevels.high}</span><b>{fmt(confidenceCounts.high)}</b></div>
              <div><span>{t("confidenceMedium")} {confidenceLevels.medium}–{confidenceLevels.high - 1}</span><b>{fmt(confidenceCounts.medium)}</b></div>
              <div><span>{t("confidenceLow")} &lt; {confidenceLevels.medium}</span><b>{fmt(confidenceCounts.low)}</b></div>
              <div><span>{t("confidenceTotalPairs")}</span><b>{fmt(confidenceCounts.total_pairs)}</b></div>
              <div>
                <span>{t("confidenceSinglePairPercent")}</span>
                <b>{fmt(confidenceCounts.single_measurement_pairs)} · {confidenceCounts.single_measurement_percentage}%</b>
              </div>
              <div>
                <span>{t("confidenceSourceUnknown")}</span>
                <b>{fmt(confidenceCounts.source_unknown_pairs)} · {confidenceCounts.source_unknown_percentage}%</b>
              </div>
            </div>
            <ul className="confidence-rules">
              <li>
                {t("confidenceMeasurementRule")}: 1 = {measurementPoints.one}, 2 = {measurementPoints.two},
                {" "}3–{measurementThresholds.three_to_four_max} = {measurementPoints.three_to_four},
                {" "}{measurementThresholds.three_to_four_max + 1}+ = {measurementPoints.five_or_more}.
              </li>
              <li>
                {t("confidenceAgreementRule")} (1–4): range ≤{agreementRanges[0]} = {confidenceConfig.agreement_points.up_to_0_5},
                {" "}≤{agreementRanges[1]} = {confidenceConfig.agreement_points.up_to_1_0},
                {" "}≤{agreementRanges[2]} = {confidenceConfig.agreement_points.up_to_1_5},
                {" "}&gt;{agreementRanges[2]} = {confidenceConfig.agreement_points.over_1_5}.
              </li>
              <li>
                {t("confidenceAgreementRule")} (5+): IQR ≤{agreementIqrRanges[0]} = {confidenceConfig.agreement_points.up_to_0_5},
                {" "}≤{agreementIqrRanges[1]} = {confidenceConfig.agreement_points.up_to_1_0},
                {" "}≤{agreementIqrRanges[2]} = {confidenceConfig.agreement_points.up_to_1_5},
                {" "}&gt;{agreementIqrRanges[2]} = {confidenceConfig.agreement_points.over_1_5}.
              </li>
              <li>
                {t("confidenceSourceRule")}: 1 = {sourcePoints.one}, 2 = {sourcePoints.two},
                {" "}{sourceThresholds.two + 1}+ = {sourcePoints.three_or_more}.
              </li>
              <li>
                {t("confidenceAssayRule")}: B = {confidenceConfig.assay_type_points.B},
                {" "}F = {confidenceConfig.assay_type_points.F},
                {" "}other/unknown = {confidenceConfig.assay_type_points.other_or_unknown}.
              </li>
              <li>
                {t("confidenceChemblRule")}: 9 = {confidenceConfig.confidence_score_points.nine},
                {" "}7–8 = {confidenceConfig.confidence_score_points.seven_to_eight},
                {" "}other/unavailable = {confidenceConfig.confidence_score_points.other_or_unavailable}.
              </li>
              <li>{t("confidencePenaltyRule")}: −{confidenceConfig.penalty_per_flag} points.</li>
              <li>
                {t("confidenceHigh")} ≥{confidenceLevels.high}; {t("confidenceMedium")} {confidenceLevels.medium}–{confidenceLevels.high - 1};
                {" "}{t("confidenceLow")} &lt;{confidenceLevels.medium}. {t("confidenceSingleMeasurementRule")}
              </li>
            </ul>
            <p className="note">{t("confidenceAgreementRobust")} {t("confidenceOutlierRule")} {outlierIqrMultiplier}×IQR.</p>
            <p className="note">{t("confidenceSourceAssumption")} {t("confidenceMissingDataRule")}</p>
            <p className="confidence-warning">{t("confidenceDisclaimer")}</p>
          </section>
        )}

        <section className="panel" style={{ marginTop: 12 }}>
          <h2>{t("assayProfile")}</h2>
          <div className="quality-list">
            <div><span>{t("missingSmiles")}</span><b>{fmt(dataset.missing_smiles)}</b></div>
            <div><span>{t("missingFasta")}</span><b>{fmt(dataset.missing_fasta)}</b></div>
            <div><span>{t("yearRange")}</span><b>{dataset.year_range ? `${dataset.year_range[0]}–${dataset.year_range[1]}` : "—"}</b></div>
          </div>
          <div className="assay-list">
            {(dataset.assay_types || []).map((item) => (
              <span key={item.type}>{item.type}: <b>{fmt(item.count)}</b></span>
            ))}
          </div>
        </section>

        {quality && (
          <section className="panel" style={{ marginTop: 12 }}>
            <h2>Dataset quality and repeatability</h2>
            <div className="quality-list">
              <div><span>Missing SMILES</span><b>{fmt(quality.missing_smiles)} · {quality.missing_smiles_percent}%</b></div>
              <div><span>pChEMBL coverage</span><b>{fmt(quality.pchembl_count)} · {quality.pchembl_percent}%</b></div>
              <div><span>Pairs with repeated measurements</span><b>{fmt(quality.pairs_with_repeat_measurements)}</b></div>
            </div>
            <div className="assay-list">
              {(quality.assay_types || []).slice(0, 12).map((item) => (
                <span key={item.type}>{item.type}: <b>{fmt(item.count)}</b></span>
              ))}
            </div>
            <div className="assay-list">
              {(quality.year_distribution || []).slice(0, 12).map((item) => (
                <span key={item.year}>{item.year}: <b>{fmt(item.count)}</b></span>
              ))}
            </div>
          </section>
        )}

        <section className="panel limitations-panel" style={{ marginTop: 12 }}>
          <h2>{t("limitations")}</h2>
          <ul>
            {data.limitations.map((item) => <li key={item}>{item}</li>)}
            <li>{t("confidenceLimitSource")}</li>
            <li>{t("confidenceLimitMeaning")}</li>
            <li>{t("confidenceLimitSingle")}</li>
            <li>{t("confidenceLimitAvailable")}</li>
          </ul>
        </section>
      </div>
    </main>
  );
}
