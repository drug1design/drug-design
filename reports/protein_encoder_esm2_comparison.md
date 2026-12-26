# ESM-2 against the hashed k-mer protein encoder

The classifier encodes a target as amino-acid composition plus CRC32-hashed
3-mer counts: statistics of the sequence that carry nothing about structure,
binding site or evolutionary relationship. The obvious suspicion was that this
is what holds the cold-target split below the other two, and that a protein
language model would fix it.

It does not, on this data. The result is recorded here so the experiment is not
repeated.

## Setup

* Dataset: `data/processed/activity_dataset.csv`, 127,067 labelled pairs over
  1,474 targets, built by `scripts/build_activity_dataset.py`.
* Compound side held fixed: RDKit Morgan fingerprint, radius 2, 2,048 bits.
* Protein side, one of:
  * `kmer_1025` — the shipped encoder: 20 amino-acid composition fractions,
    1,024 hashed 3-mer buckets, normalized log length.
  * `esm2_480` — mean-pooled last hidden layer of
    `facebook/esm2_t12_35M_UR50D`, 480 dimensions, produced by
    `scripts/embed_targets_esm2.py`.
  * both concatenated.
* Same forest for every row: 200 trees, `min_samples_leaf=2`,
  `max_features="sqrt"`, balanced subsample class weights, seed 42.
* Same splits for every row, seed 42. The cold-target holdout is drawn only
  from targets carrying a usable mix of both classes.

## Results

ROC AUC on held-out data:

| Protein encoder | random | cold compound | cold protein |
|---|---:|---:|---:|
| `kmer_1025` (shipped) | 0.9587 | 0.9607 | **0.8133** |
| `esm2_480` | **0.9628** | **0.9624** | 0.8068 |
| both concatenated | 0.9598 | not run | 0.8015 |

Accuracy on the cold-target split, where the difference is largest:

| Protein encoder | accuracy | balanced accuracy | F1 |
|---|---:|---:|---:|
| `kmer_1025` | **0.7346** | **0.7171** | **0.6564** |
| `esm2_480` | 0.6893 | 0.6593 | 0.5459 |
| both concatenated | 0.6990 | 0.6653 | 0.5406 |

## Reading

ESM-2 is marginally ahead on the two splits where the target is already known
(+0.004 and +0.002 ROC AUC), which is within the range a different seed could
produce and is not worth a model change on its own.

On the split it was supposed to fix it is slightly behind on ROC AUC and
clearly behind on accuracy and F1. Concatenating the two encoders does not
recover it either, so this is not a case of the forest simply needing both
views.

Why, as far as this experiment can say: a 480-dimensional dense embedding gives
`max_features="sqrt"` far fewer informative columns to sample than the sparse
k-mer counts do, and mean-pooling a whole sequence averages away the local
detail that distinguishes one kinase pocket from another. The 35M checkpoint is
also the small end of ESM-2.

## What would still be worth trying

* The 650M or 3B ESM-2 checkpoints. Roughly twenty times the compute, so they
  need a GPU for a few thousand sequences, which this environment has not got.
* Pooling over the binding site rather than the whole chain, which needs
  residue-level site annotations the dataset does not carry.
* A model that consumes the embedding directly instead of a forest over it:
  dense embeddings suit a neural head better than a tree ensemble that samples
  the square root of its columns.

Until one of those is tested, the shipped encoder stays `kmer_1025`.
