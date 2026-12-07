# TDC DTI Baseline Inputs

These tab-separated files were retrieved from the official TDC Dataverse dataset (persistent identifier `doi:10.7910/DVN/21LKWG`) on 2026-12-07 using the TDC file identifiers recorded below.

| Dataset | Dataverse file ID | Raw file | SHA-256 |
|---|---:|---|---|
| DAVIS | 5219748 | `davis.tab` | `6d4c6809dcb7c5da2b91a32d594d6935b75484940bde4d18055eb5e1059262f4` |
| KIBA | 5255037 | `kiba.tab` | `eb77bed3ba64cc0cd07e05ff7f4b94f94a866a54cf673bb2c798cfeb0ebe2322` |
| BindingDB Kd | 4291555 | `bindingdb_kd.tab` | `b72a38ae07a75d5d4c269d2776b6e62e0edde29ff7cf8a323158c08951f808d1` |

The split follows the TDC DTI `get_split()` default: random, seed 42, 70% train / 10% validation / 20% test. The script reproduces TDC's documented pandas sampling procedure and the metrics JSON records usable row counts and model measurements. Dataset-level license information is not specified uniformly by TDC; see the [TDC DTI dataset page](https://tdcommons.ai/multi_pred_tasks/dti/) before redistribution.

The loaded ChEMBL SQLite database is separate. Its release and extraction date are not recorded in its database or import checkpoint; the app does not label it as ChEMBL 37.
