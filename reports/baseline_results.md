# Davis baseline results

All models were fit using only each split's training rows. Validation rows were predicted but not used for fitting or hyperparameter selection. Metrics below are computed on test labels only.

| Baseline | Split | Test rows | MSE | RMSE | CI | Pearson | Spearman |
|---|---:|---:|---:|---:|---:|---:|---:|
| B1 global mean | random | 2578 | 0.614625 | 0.783980 | 0.500000 | N/A | N/A |
| B2 per-target mean | random | 2578 | 0.577141 | 0.759698 | 0.634128 | 0.266681 | 0.243724 |
| B3 per-drug mean | random | 2578 | 0.460596 | 0.678672 | 0.753307 | 0.501473 | 0.456308 |
| B4 Morgan + protein 3-mer Ridge | random | 2578 | 0.421871 | 0.649516 | 0.787841 | 0.566826 | 0.513428 |
| B1 global mean | cold_protein | 2584 | 0.916558 | 0.957370 | 0.500000 | N/A | N/A |
| B2 per-target mean | cold_protein | 2584 | 0.916558 | 0.957370 | 0.500000 | N/A | N/A |
| B3 per-drug mean | cold_protein | 2584 | 0.718942 | 0.847904 | 0.739020 | 0.469437 | 0.462998 |
| B4 Morgan + protein 3-mer Ridge | cold_protein | 2584 | 0.647691 | 0.804793 | 0.771728 | 0.537686 | 0.523822 |
| B1 global mean | cold_drug | 2653 | 0.557171 | 0.746439 | 0.500000 | N/A | N/A |
| B2 per-target mean | cold_drug | 2653 | 0.501764 | 0.708353 | 0.662546 | 0.326658 | 0.307645 |
| B3 per-drug mean | cold_drug | 2653 | 0.557171 | 0.746439 | 0.500000 | N/A | N/A |
| B4 Morgan + protein 3-mer Ridge | cold_drug | 2653 | 0.470753 | 0.686115 | 0.714920 | 0.407520 | 0.404004 |

CI is the concordance index; pairs tied on true affinity are skipped, and prediction ties receive half credit. Correlation is N/A for a constant predictor.
