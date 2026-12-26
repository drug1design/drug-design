# Davis Random Forest cold-split results

_These forests are fitted on each split's train rows alone. The served model's
manifest no longer copies these numbers: `scripts/train_served_davis.py` measures
its own, on train+validation rows, and records which model each number describes._

Forest settings: `n_estimators=200`, `max_features=0.33`, `min_samples_leaf=2`, `n_jobs=-1`, `random_state=42`. Features reuse `dti_baseline.py`: Morgan radius 2/512 bits plus 20 amino-acid fractions and normalized log sequence length. Baseline rows are copied from `reports/baseline_results.json`; only training rows fit each forest.

## random

| Baseline | MSE | RMSE | CI | Pearson | Spearman |
|---|---:|---:|---:|---:|---:|
| global mean | 0.614625 | 0.783980 | 0.500000 | N/A | N/A |
| per-target mean | 0.577141 | 0.759698 | 0.634128 | 0.266681 | 0.243724 |
| per-drug mean | 0.460596 | 0.678672 | 0.753307 | 0.501473 | 0.456308 |
| Ridge | 0.421871 | 0.649516 | 0.787841 | 0.566826 | 0.513428 |
| RandomForest | 0.340575 | 0.583588 | 0.825483 | 0.669695 | 0.578035 |

RandomForest CI minus per-drug mean CI: **+0.072176**; beats per-drug mean by 0.072176 CI.
Elapsed seconds: 17.719.

Top 10 RandomForest feature importances:

| Rank | Feature | Group | Importance |
|---:|---|---|---:|
| 1 | `normalized_log_sequence_length` | Protein composition/length | 0.03988405 |
| 2 | `aa_fraction_W` | Protein composition/length | 0.03649067 |
| 3 | `aa_fraction_C` | Protein composition/length | 0.03373207 |
| 4 | `aa_fraction_Y` | Protein composition/length | 0.03257323 |
| 5 | `aa_fraction_V` | Protein composition/length | 0.03216665 |
| 6 | `morgan_bit_244` | Morgan fingerprint | 0.03208764 |
| 7 | `aa_fraction_F` | Protein composition/length | 0.03204321 |
| 8 | `aa_fraction_R` | Protein composition/length | 0.03162516 |
| 9 | `aa_fraction_H` | Protein composition/length | 0.03145845 |
| 10 | `aa_fraction_S` | Protein composition/length | 0.03067992 |

## cold_protein

| Baseline | MSE | RMSE | CI | Pearson | Spearman |
|---|---:|---:|---:|---:|---:|
| global mean | 0.916558 | 0.957370 | 0.500000 | N/A | N/A |
| per-target mean | 0.916558 | 0.957370 | 0.500000 | N/A | N/A |
| per-drug mean | 0.718942 | 0.847904 | 0.739020 | 0.469437 | 0.462998 |
| Ridge | 0.647691 | 0.804793 | 0.771728 | 0.537686 | 0.523822 |
| RandomForest | 0.610138 | 0.781113 | 0.783300 | 0.581732 | 0.544424 |

RandomForest CI minus per-drug mean CI: **+0.044280**; beats per-drug mean by 0.044280 CI.
Elapsed seconds: 18.835.

Top 10 RandomForest feature importances:

| Rank | Feature | Group | Importance |
|---:|---|---|---:|
| 1 | `normalized_log_sequence_length` | Protein composition/length | 0.03745388 |
| 2 | `aa_fraction_C` | Protein composition/length | 0.03526489 |
| 3 | `aa_fraction_W` | Protein composition/length | 0.03510214 |
| 4 | `morgan_bit_244` | Morgan fingerprint | 0.03446151 |
| 5 | `aa_fraction_V` | Protein composition/length | 0.03241191 |
| 6 | `aa_fraction_H` | Protein composition/length | 0.03173109 |
| 7 | `aa_fraction_Y` | Protein composition/length | 0.03039989 |
| 8 | `aa_fraction_F` | Protein composition/length | 0.02986919 |
| 9 | `aa_fraction_S` | Protein composition/length | 0.02950456 |
| 10 | `aa_fraction_R` | Protein composition/length | 0.02871161 |

## cold_drug

| Baseline | MSE | RMSE | CI | Pearson | Spearman |
|---|---:|---:|---:|---:|---:|
| global mean | 0.557171 | 0.746439 | 0.500000 | N/A | N/A |
| per-target mean | 0.501764 | 0.708353 | 0.662546 | 0.326658 | 0.307645 |
| per-drug mean | 0.557171 | 0.746439 | 0.500000 | N/A | N/A |
| Ridge | 0.470753 | 0.686115 | 0.714920 | 0.407520 | 0.404004 |
| RandomForest | 0.434004 | 0.658789 | 0.739934 | 0.483234 | 0.456047 |

RandomForest CI minus per-drug mean CI: **+0.239934**; beats per-drug mean by 0.239934 CI.
Elapsed seconds: 17.419.

Top 10 RandomForest feature importances:

| Rank | Feature | Group | Importance |
|---:|---|---|---:|
| 1 | `normalized_log_sequence_length` | Protein composition/length | 0.04060597 |
| 2 | `aa_fraction_W` | Protein composition/length | 0.03487783 |
| 3 | `aa_fraction_V` | Protein composition/length | 0.03402162 |
| 4 | `morgan_bit_244` | Morgan fingerprint | 0.03333636 |
| 5 | `aa_fraction_C` | Protein composition/length | 0.03246756 |
| 6 | `aa_fraction_S` | Protein composition/length | 0.03232520 |
| 7 | `aa_fraction_Y` | Protein composition/length | 0.03230797 |
| 8 | `aa_fraction_F` | Protein composition/length | 0.03200489 |
| 9 | `aa_fraction_H` | Protein composition/length | 0.03157752 |
| 10 | `aa_fraction_R` | Protein composition/length | 0.02884457 |
