# Davis protein encoder comparison

New nearest-neighbour cosine uses the full 1025-dimensional protein encoder output over 303 cold-protein training targets; self-target comparisons are excluded.

| Protein encoder | Nearest-neighbour cosine min | Median |
|---|---:|---:|
| Old amino-acid composition + length | 0.990891 | 0.998386 |
| New hashed 3-mer + length | 0.591063 | 0.761726 |

## cold_protein metrics

| Model | MSE | RMSE | CI | Pearson | Spearman | CI margin vs per-drug |
|---|---:|---:|---:|---:|---:|---:|
| old composition + length RF | 0.610138 | 0.781113 | 0.783300 | 0.581732 | 0.544424 | 0.044280 |
| new hashed 3-mer RF | 0.669851 | 0.818444 | 0.762816 | 0.518499 | 0.507862 | 0.023796 |
| per-drug mean | 0.718942 | 0.847904 | 0.739020 | 0.469437 | 0.462998 | 0.000000 |

Margin increase from new representation: **-0.020484 CI**. Decision: **retain current served model**.
