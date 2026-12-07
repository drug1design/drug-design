# Davis DTI data report

- Raw file: `data/raw/davis_raw.csv`
- Clean file: `data/processed/davis_clean.csv`
- Final rows: 25,772
- Unique compounds (canonical SMILES): 68
- Unique proteins (sequences): 379
- Unique target IDs: 379
- Y min/max/mean/std: 5.000000 / 10.795880 / 5.408461 / 0.831070
- `is_fill` rows (pKd rounded to one decimal equals 5.0): 18,416
- SMILES length percentiles: p0=32.00, p25=45.00, p50=53.00, p75=61.25, p90=70.00, p95=72.00, p100=81.00
- Sequence length percentiles: p0=244.00, p25=479.00, p50=632.00, p75=954.00, p90=1288.00, p95=1400.00, p100=2549.00

The raw file stored Y as Kd in nM. Applied conversion: pKd = -log10(Kd_nM * 1e-9). The final cleaned dataset contains 25,772 rows.

## Cleaning row counts

| Step | Before | After | Removed | Removed % | Duplicate groups merged |
|---|---:|---:|---:|---:|---:|
| 1. Drop null Drug/Target/Y | 25,772 | 25,772 | 0 | 0.00% | 0 |
| 2. Canonicalize SMILES | 25,772 | 25,772 | 0 | 0.00% | 0 |
| 3. Deduplicate canonical_smiles + Target | 25,772 | 25,772 | 0 | 0.00% | 0 |
| 4. Drop nonstandard protein sequences | 25,772 | 25,772 | 0 | 0.00% | 0 |
| 5. Convert Y to pKd and drop outside [3, 12] | 25,772 | 25,772 | 0 | 0.00% | 0 |
| 6. Add is_fill = (round(pKd, 1) == 5.0) | 25,772 | 25,772 | 0 | 0.00% | 0 |

## Ten most frequent targets

| Target ID | Rows |
|---|---:|
| AAK1 | 68 |
| ABL1p | 68 |
| ABL2 | 68 |
| ACVR1 | 68 |
| ACVR1B | 68 |
| ACVR2A | 68 |
| ACVR2B | 68 |
| ACVRL1 | 68 |
| ADCK3 | 68 |
| ADCK4 | 68 |
