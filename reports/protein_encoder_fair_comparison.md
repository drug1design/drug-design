# Fair Davis protein encoder comparison

Cold-protein evaluation. Ridge alpha was chosen by validation MSE from {0.1, 1, 10, 100}, then refit on train + validation. HistGradientBoosting and RandomForest were fit on train + validation. Test labels were used only for scoring. RandomForest used max_features=170 for both representations.

Validation-selected Ridge alpha: amino-acid composition = 0.1; hashed 3-mer = 100.

| Model / encoder | MSE | RMSE | CI | Pearson | Spearman | Margin vs per-drug CI |
|---|---:|---:|---:|---:|---:|---:|
| Ridge (amino-acid composition) | 0.690811 | 0.831150 | 0.759590 | 0.499535 | 0.502966 | 0.020570 |
| Ridge (hashed 3-mer) | 0.683070 | 0.826480 | 0.764036 | 0.509980 | 0.510909 | 0.025016 |
| HistGradientBoosting (amino-acid composition) | 0.579298 | 0.761116 | 0.787692 | 0.608999 | 0.551092 | 0.048672 |
| HistGradientBoosting (hashed 3-mer) | 0.646388 | 0.803983 | 0.764833 | 0.541622 | 0.511899 | 0.025814 |
| RandomForest max_features=170 (amino-acid composition) | 0.591194 | 0.768892 | 0.791669 | 0.595788 | 0.559547 | 0.052650 |
| RandomForest max_features=170 (hashed 3-mer) | 0.650229 | 0.806368 | 0.773699 | 0.540926 | 0.527404 | 0.034680 |
| per-drug mean | 0.718942 | 0.847904 | 0.739020 | 0.469437 | 0.462998 | 0.000000 |

Per-drug mean CI: **0.739020**.

**Verdict:** NO overall - hashed 3-mer improves Ridge CI by +0.004446, but lowers HistGradientBoosting CI by -0.022859; the best amino-acid all-feature model (HistGradientBoosting, CI 0.787692) beats the best 3-mer model (HistGradientBoosting, CI 0.764833) by 0.022859. Keep the current served model.
