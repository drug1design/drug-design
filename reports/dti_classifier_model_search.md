# Activity classifier model search

The shipped activity classifier first generalized poorly to targets it had never
seen: ROC AUC 0.789 on the cold-target split, against 0.961 random and 0.949
cold-compound. This file records every configuration tried to raise that number,
including the ones that lost, so the next attempt does not repeat them.

## Method

Tuning never touched the test splits that `scripts/train_dti_classifier.py`
reports. A separate validation cold-target split was carved out of the training
pool: the repository's own cold-target test split (seed 42, 79 targets, 11,737
rows, majority 0.5360) was reproduced exactly and set aside, then a second
cold-target split (seed 1234, 79 targets, 14,093 rows, majority 0.5522) was
taken from the remaining 113,530 training rows. Three assertions confirmed that
no target appears in more than one of fit, validation and test. Every number
below is validation ROC AUC. The split definitions were not changed.

The first two screens used 40,000 subsampled fit rows for speed; the rows are
noted per table. The final candidates were refit on all 113,530.

## Protein representation (random forest, 40,000 rows)

The current encoder is CRC32-hashed 3-mer counts. None of the alternatives beat
it, so the encoder was left alone.

| Protein features | Width | ROC AUC | Accuracy | Balanced acc. |
| --- | --- | --- | --- | --- |
| hashed 3-mers (current) | 3,093 | **0.7575** | 0.6953 | 0.6933 |
| dipeptide composition | 2,469 | 0.7460 | 0.6808 | 0.6658 |
| CTD descriptors | 2,196 | 0.7555 | 0.6775 | 0.6549 |
| 3-mers + CTD | 3,241 | 0.7218 | 0.6539 | 0.6312 |
| dipeptide + CTD | 2,617 | 0.7441 | 0.6744 | 0.6547 |

ESM-2 embeddings were tested earlier and also lost; see
`reports/protein_encoder_esm2_comparison.md`.

## Model family and forest hyperparameters (40,000 rows)

| Configuration | ROC AUC | Accuracy | Balanced acc. |
| --- | --- | --- | --- |
| random forest, `max_features="sqrt"` (then current) | 0.7575 | 0.6953 | 0.6933 |
| random forest, `max_features=0.02` | 0.7622 | 0.6906 | 0.6875 |
| random forest, `max_features=0.05` | 0.7888 | 0.7258 | 0.7149 |
| random forest, `max_features=0.12` | 0.7991 | 0.7247 | 0.7086 |
| random forest, `min_samples_leaf=8` | 0.7010 | 0.6503 | 0.6352 |
| random forest, `min_samples_leaf=20` | 0.6771 | 0.6300 | 0.6108 |
| extra trees | 0.8076 | 0.7408 | 0.7352 |
| logistic regression, `C=0.1` | 0.8463 | 0.7719 | 0.7634 |

Raising the leaf floor hurts, which matches the earlier finding that a floor of
5 cost real accuracy. The surprise is that a linear model beat every tree
ensemble: deep forest trees key on individual targets, and the cold-target split
is exactly the case where those targets are taken away.

## Full training set (113,530 rows)

| Model | ROC AUC | Accuracy | Balanced acc. | Fit time |
| --- | --- | --- | --- | --- |
| random forest, 160 trees, leaf 2, sqrt (then current) | 0.8050 | 0.7446 | 0.7398 | 48 s |
| extra trees, 160 trees | 0.8304 | 0.7643 | 0.7626 | 94 s |
| logistic regression, `C=0.01` | 0.8462 | 0.7724 | 0.7626 | 8 s |
| logistic regression, `C=0.03` | 0.8543 | 0.7796 | 0.7709 | 11 s |
| logistic regression, `C=0.1` | 0.8564 | 0.7854 | 0.7782 | 18 s |
| logistic regression, `C=0.1`, balanced class weight | 0.8562 | 0.7853 | 0.7773 | 17 s |
| logistic regression, `C=0.3` | 0.8523 | 0.7829 | 0.7772 | 21 s |
| logistic regression, `C=1.0` | 0.8386 | 0.7679 | 0.7633 | 32 s |
| gradient boosting, 400 iters, 63 leaves | 0.8818 | 0.8009 | 0.7941 | 301 s |
| gradient boosting, 250 iters, 127 leaves | 0.8851 | 0.8072 | 0.8007 | 298 s |
| gradient boosting, 150 iters, 255 leaves | **0.8879** | 0.8120 | 0.8067 | 290 s |
| gradient boosting, 120 iters, 511 leaves | 0.8869 | 0.8099 | 0.8051 | 345 s |
| gradient boosting, 255 leaves, 128 bins | 0.8770 | 0.7949 | 0.7900 | 222 s |
| gradient boosting, 255 leaves, 64 bins | 0.8803 | 0.7926 | 0.7849 | 209 s |

Tree width stops paying past 127 leaves: 255 and 511 leaves differ by 0.001,
which is inside the noise of a 14,093-row split.

## Ensembles (113,530 rows)

Averaging the probabilities of the full-set models bought at most 0.0012 over
gradient boosting alone, so the served model is a single estimator.

| Blend | ROC AUC |
| --- | --- |
| gradient boosting alone | 0.8818 |
| + logistic regression | 0.8798 |
| + extra trees | 0.8799 |
| + logistic regression + extra trees | 0.8830 |
| + logistic regression + random forest | 0.8822 |
| 0.8 x gradient boosting + 0.2 x logistic regression | 0.8832 |

## What shipped, and why it is not the validation winner

`max_iter=250, learning_rate=0.1, max_leaf_nodes=127, max_bins=64`.

The 255-leaf, 255-bin configuration scored highest on validation but could not
be trained: one histogram per node over 3,073 features costs 24 bytes a bin, and
the run was killed by the kernel at 11.4 GB. Dropping to 127 leaves alone was
also killed. 64 bins brought the peak to 13.2 GB, which fits, and cost 0.008 ROC
AUC on validation. Building the feature matrix as a preallocated float32 array
instead of stacking a list of rows removed another copy of a 139,360 x 3,073
matrix.

One evaluation was then run on the untouched test splits:

| Split | Before (random forest) | After (gradient boosting) |
| --- | --- | --- |
| random, ROC AUC | 0.961 | **0.976** |
| random, accuracy | 0.899 | **0.928** |
| cold compound, ROC AUC | **0.949** | 0.943 |
| cold compound, accuracy | 0.883 | 0.861 |
| cold target, ROC AUC | 0.789 | **0.916** |
| cold target, accuracy | 0.727 | **0.837** |
| cold target, balanced accuracy | 0.721 | **0.834** |
| model file | 77 MB | 1.7 MB |

Cold-compound ROC AUC is the one number that fell, by 0.006. The cold-target
gain is 0.127 and the random gain is 0.015, so the trade was taken.
