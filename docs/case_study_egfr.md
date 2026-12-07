# EGFR evidence case study

## Scope

EGFR (CHEMBL203) has **19,118 compounds linked to the target**, of which **11,202 have at least one pChEMBL measurement**. The target has **57,656 total activity records**, including **21,286 records with pChEMBL**.
Evidence Confidence is calculated only for compound-target pairs with a pChEMBL measurement; remaining activity records are not scored.
Among the top 20 compounds ranked by maximum recorded pChEMBL: High: 5, Medium: 10, Low: 5; **2** have a single independent measurement.

Ranking remains the platform's existing maximum-pChEMBL ordering; this case study does not reorder compounds by Evidence Confidence.

## Gefitinib, erlotinib, and lapatinib

| Compound | Measurements | Sources | IQR | Outliers excluded | Agreement | Score / level | Point breakdown |
|---|---:|---:|---:|---:|---:|---|---|
| Gefitinib ([CHEMBL939](https://www.ebi.ac.uk/chembl/compound_report_card/CHEMBL939/)) | 289 | 15 | 1.515 | 3 | 0/25 | 72/100 (High) | Measurements 30, agreement 0, sources 20, assay type 15 points; 3 outliers excluded by Tukey.
| Erlotinib ([CHEMBL553](https://www.ebi.ac.uk/chembl/compound_report_card/CHEMBL553/)) | 226 | 14 | 1.700 | 1 | 0/25 | 72/100 (High) | Measurements 30, agreement 0, sources 20, assay type 15 points; 1 outlier excluded by Tukey.
| Lapatinib ([CHEMBL554](https://www.ebi.ac.uk/chembl/compound_report_card/CHEMBL554/)) | 138 | 7 | 0.750 | 17 | 18/25 | 92/100 (High) | Measurements 30, agreement 18, sources 20, assay type 15 points; 17 outliers excluded by Tukey.

A **High** level reflects the score contributions from measurement volume and source diversity (with at least two measurements and a known source required); it is not a claim that measurements are identical. In this snapshot, Gefitinib has IQR 1.515; Erlotinib has IQR 1.700; Lapatinib has IQR 0.750. The two-independent-measurement and known-source High gate still applies.

Lapatinib has 17 of 138 measurements (12.32%) excluded as Tukey outliers (1.5×IQR). Its score of 92 versus gefitinib/erlotinib (72 and 72) is due to agreement points (18 versus 0); outlier exclusion affects agreement calculation only and does not remove measurements from the data or their display.

Tukey outliers are measurements beyond 1.5×IQR from the quartile fences. They are excluded only when calculating agreement; the original measurements remain in the underlying records and are not removed from display.

## Exceptional single values (unconfirmed; review source)

- **[CHEMBL176582](https://www.ebi.ac.uk/chembl/compound_report_card/CHEMBL176582/):** pChEMBL 11.00, one independent measurement, score 17/100 (Low). Exceptional value from one measurement, unconfirmed; review the original source (possible unit or data-entry error).
- **[CHEMBL174426](https://www.ebi.ac.uk/chembl/compound_report_card/CHEMBL174426/):** pChEMBL 10.60, one independent measurement, score 17/100 (Low). Exceptional value from one measurement, unconfirmed; review the original source (possible unit or data-entry error).
- **[CHEMBL3613702](https://www.ebi.ac.uk/chembl/compound_report_card/CHEMBL3613702/):** pChEMBL 10.43, one independent measurement, score 17/100 (Low). Exceptional value from one measurement, unconfirmed; review the original source (possible unit or data-entry error).

Low confidence here means the platform has insufficient independent confirmation under its scoring rules; it does **not** establish that the compound is weak or inactive. A high pChEMBL observation can be important while remaining unconfirmed by other measurements.

## Repeatability and source coverage

For EGFR, **61.19%** of scored compound-target pairs have one independent measurement and **26.66%** have no known publication journal source proxy.
Across the platform, the corresponding percentages are **65.50%** and **23.10%**.

At EGFR, 11,202 of 19,118 target-linked compounds have pChEMBL; 21,286 of 57,656 activity records carry pChEMBL. The platform-level rates above use scored compound-target pairs (those with pChEMBL).

## What this analysis does not prove

This descriptive analysis does not establish compound effectiveness, clinical benefit, causality, or prospective prediction performance. It does not show that the top-ranked compound is a drug candidate, and it does not demonstrate that any molecule is inactive. It reports transparency about recorded experimental evidence only.

## Reproducibility

Run `python scripts/case_study_egfr.py` from the backend directory. The script reads `data/dti.db`, groups activities by compound and target, applies the platform's current independent-measurement and Evidence Confidence rules, ranks compounds by the same maximum pChEMBL value used by the API, and writes this Markdown file. The database does not record a ChEMBL release in this snapshot; no release was inferred.

## ملخص بالعربية

يعرض هذا التحليل بيانات EGFR المسجلة في المنصة: 19,118 مركّبًا مرتبطًا بالهدف، منها 11,202 لها قياس pChEMBL، و57,656 سجل نشاط، منها 21,286 لها pChEMBL. تُحسب درجة الثقة للأزواج ذات قياس pChEMBL فقط؛ وهي تصف جودة الدليل وتكراره لا فعالية المركّب.
