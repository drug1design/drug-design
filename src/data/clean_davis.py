"""Validate, canonicalize, summarize, and split the raw Davis DTI table."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from rdkit import Chem


ROOT = Path(__file__).resolve().parents[2]
RAW_PATH = ROOT / "data" / "raw" / "davis_raw.csv"
PROCESSED_DIR = ROOT / "data" / "processed"
CLEAN_PATH = PROCESSED_DIR / "davis_clean.csv"
SPLITS_PATH = PROCESSED_DIR / "splits.json"
REPORT_DIR = ROOT / "reports"
REPORT_PATH = REPORT_DIR / "data_report.md"
SEED = 42
STANDARD_AMINO_ACIDS = set("ACDEFGHIKLMNPQRSTVWY") | {"X"}


class StopCleaning(Exception):
    """Raised after a step exceeds the user's five-percent removal limit."""


def initialize_reports() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("invalid_smiles.txt", "invalid_sequences.txt", "corrupt_y.txt", "deduplication.log", "cleaning_warnings.txt"):
        (REPORT_DIR / name).write_text("", encoding="utf-8")


def append_log(filename: str, message: str) -> None:
    with (REPORT_DIR / filename).open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def resolve_column(frame: pd.DataFrame, canonical: str, *aliases: str) -> str:
    lookup = {str(column).strip().lower().replace("_", ""): column for column in frame.columns}
    for name in (canonical, *aliases):
        key = name.strip().lower().replace("_", "")
        if key in lookup:
            return lookup[key]
    raise ValueError(f"Required Davis column not found: {canonical}. Columns: {list(frame.columns)}")


def normalize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    mapping = {
        resolve_column(frame, "Drug_ID", "drugid"): "Drug_ID",
        resolve_column(frame, "Drug", "smiles"): "Drug",
        resolve_column(frame, "Target_ID", "targetid"): "Target_ID",
        resolve_column(frame, "Target", "sequence"): "Target",
        resolve_column(frame, "Y", "label", "affinity"): "Y",
    }
    return frame.rename(columns=mapping).copy()


def record_step(
    counts: list[dict[str, Any]],
    name: str,
    before: int,
    after: int,
    *,
    merged_groups: int = 0,
) -> None:
    removed = before - after
    fraction = removed / before if before else 0.0
    item = {
        "step": name,
        "before": before,
        "after": after,
        "removed": removed,
        "removed_percent": fraction * 100,
        "merged_groups": merged_groups,
    }
    counts.append(item)
    suffix = f"; duplicate groups merged={merged_groups}" if merged_groups else ""
    print(
        f"{name}: before={before:,}, after={after:,}, removed={removed:,} "
        f"({fraction * 100:.2f}%){suffix}"
    )
    if fraction > 0.05:
        warning = (
            f"WARNING: {name} removed {fraction * 100:.2f}% of rows, more than 5%; "
            "cleaning stopped at this step."
        )
        print(warning)
        append_log("cleaning_warnings.txt", warning)
        raise StopCleaning(warning)


def write_invalid_smiles(rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    with (REPORT_DIR / "invalid_smiles.txt").open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(f"Drug_ID={row['Drug_ID']!r}\tDrug={row['Drug']!r}\n")


def canonicalize_smiles(frame: pd.DataFrame) -> pd.DataFrame:
    canonical: list[str | None] = []
    invalid_rows: list[dict[str, Any]] = []
    for row in frame.itertuples(index=False):
        drug_id = getattr(row, "Drug_ID")
        smiles = getattr(row, "Drug")
        molecule = Chem.MolFromSmiles(str(smiles))
        if molecule is None:
            canonical.append(None)
            invalid_rows.append({"Drug_ID": drug_id, "Drug": smiles})
        else:
            canonical.append(Chem.MolToSmiles(molecule, canonical=True))
    write_invalid_smiles(invalid_rows)
    result = frame.copy()
    result["canonical_smiles"] = canonical
    return result[result["canonical_smiles"].notna()].copy()


def deduplicate(frame: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    group_sizes = frame.groupby(["canonical_smiles", "Target"], sort=False, dropna=False).size()
    merged_groups = int((group_sizes > 1).sum())
    rows_merged = int((group_sizes - 1).clip(lower=0).sum())
    append_log(
        "deduplication.log",
        f"duplicate_groups_merged={merged_groups}; rows_merged={rows_merged}; "
        "grouping=(canonical_smiles, Target); Y=group mean",
    )
    reduced = (
        frame.groupby(["canonical_smiles", "Target"], sort=False, dropna=False, as_index=False)
        .agg(Drug_ID=("Drug_ID", "first"), Target_ID=("Target_ID", "first"), Y=("Y", "mean"))
    )
    return reduced, merged_groups


def filter_sequences(frame: pd.DataFrame) -> pd.DataFrame:
    normalized = frame["Target"].astype(str).str.upper().str.strip()
    invalid_mask = ~normalized.map(lambda sequence: all(letter in STANDARD_AMINO_ACIDS for letter in sequence))
    invalid = frame.loc[invalid_mask]
    if not invalid.empty:
        with (REPORT_DIR / "invalid_sequences.txt").open("a", encoding="utf-8") as handle:
            for row in invalid.itertuples(index=False):
                bad = "".join(sorted(set(str(row.Target).upper()) - STANDARD_AMINO_ACIDS))
                handle.write(f"Target_ID={row.Target_ID!r}\tinvalid_characters={bad!r}\n")
    result = frame.loc[~invalid_mask].copy()
    result["Target"] = normalized.loc[~invalid_mask]
    return result


def convert_and_filter_corrupt_y(frame: pd.DataFrame) -> tuple[pd.DataFrame, str, str]:
    raw_y = pd.to_numeric(frame["Y"], errors="coerce")
    print("\nY.describe() before unit detection/conversion:")
    print(raw_y.describe().to_string())
    print("\n5 most frequent raw Y values:")
    print(raw_y.value_counts(dropna=False).head(5).to_string())

    median = raw_y.median()
    if median > 50:
        raw_units = "Kd in nM"
        conversion = "pKd = -log10(Kd_nM * 1e-9)"
        print(f"Units detected: {raw_units}; branch taken: convert to pKd using {conversion}")
        with np.errstate(divide="ignore", invalid="ignore"):
            p_kd = -np.log10(raw_y * 1e-9)
    else:
        raw_units = "pKd"
        conversion = "none; Y was already pKd"
        print(f"Units detected: {raw_units}; branch taken: keep Y as pKd (no conversion)")
        p_kd = raw_y.copy()

    print("\nY.describe() after pKd conversion:")
    print(p_kd.describe().to_string())

    converted = frame.copy()
    converted["raw_Y"] = raw_y
    converted["Y"] = p_kd
    invalid_mask = p_kd.isna() | ~p_kd.between(3, 12, inclusive="both")
    invalid = converted.loc[invalid_mask].copy()
    if not invalid.empty:
        invalid[["Drug_ID", "canonical_smiles", "Target_ID", "raw_Y", "Y"]].to_csv(
            REPORT_DIR / "corrupt_y.txt", sep="\t", index=False, header=True
        )
    result = converted.loc[~invalid_mask].copy()
    result["Y"] = p_kd.loc[~invalid_mask].astype(float)
    result = result.drop(columns="raw_Y")
    return result, raw_units, conversion


def percentile_summary(values: pd.Series) -> str:
    quantiles = values.quantile([0, 0.25, 0.5, 0.75, 0.9, 0.95, 1])
    return ", ".join(f"p{int(percentile * 100)}={value:.2f}" for percentile, value in quantiles.items())


def make_report(frame: pd.DataFrame, counts: list[dict[str, Any]], raw_units: str, conversion: str) -> str:
    y = frame["y"].astype(float)
    y_std = y.std(ddof=1)
    summary = [
        "# Davis DTI data report",
        "",
        f"- Raw file: `{RAW_PATH.relative_to(ROOT).as_posix()}`",
        f"- Clean file: `{CLEAN_PATH.relative_to(ROOT).as_posix()}`",
        f"- Final rows: {len(frame):,}",
        f"- Unique compounds (canonical SMILES): {frame['smiles'].nunique():,}",
        f"- Unique proteins (sequences): {frame['sequence'].nunique():,}",
        f"- Unique target IDs: {frame['target_id'].nunique():,}",
        f"- Y min/max/mean/std: {y.min():.6f} / {y.max():.6f} / {y.mean():.6f} / {y_std:.6f}",
        f"- `is_fill` rows (pKd rounded to one decimal equals 5.0): {int(frame['is_fill'].sum()):,}",
        f"- SMILES length percentiles: {percentile_summary(frame['smiles'].str.len())}",
        f"- Sequence length percentiles: {percentile_summary(frame['sequence'].str.len())}",
        "",
        f"The raw file stored Y as {raw_units}. Applied conversion: {conversion}. The final cleaned dataset contains {len(frame):,} rows.",
        "",
        "## Cleaning row counts",
        "",
        "| Step | Before | After | Removed | Removed % | Duplicate groups merged |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for item in counts:
        summary.append(
            f"| {item['step']} | {item['before']:,} | {item['after']:,} | "
            f"{item['removed']:,} | {item['removed_percent']:.2f}% | {item['merged_groups']:,} |"
        )
    summary.extend(["", "## Ten most frequent targets", "", "| Target ID | Rows |", "|---|---:|"])
    frequencies = frame["target_id"].value_counts().head(10)
    for target_id, count in frequencies.items():
        summary.append(f"| {target_id} | {count:,} |")
    return "\n".join(summary) + "\n"


def grouped_indices(frame: pd.DataFrame, column: str, seed: int) -> dict[str, list[int]]:
    keys = frame[column].astype(str)
    unique_keys = keys.drop_duplicates().to_numpy(copy=True)
    rng = np.random.default_rng(seed)
    rng.shuffle(unique_keys)
    row_counts = keys.value_counts().to_dict()
    total_rows = len(frame)

    def take_until_target(candidates: list[str], target_rows: float) -> tuple[list[str], list[str]]:
        selected: list[str] = []
        selected_rows = 0
        remaining: list[str] = []
        for key in candidates:
            if selected_rows < target_rows:
                selected.append(key)
                selected_rows += int(row_counts[key])
            else:
                remaining.append(key)
        return selected, remaining

    test_keys, remaining_keys = take_until_target(list(unique_keys), total_rows * 0.10)
    validation_keys, train_keys = take_until_target(remaining_keys, total_rows * 0.10)
    split_keys = {
        "train": set(train_keys),
        "validation": set(validation_keys),
        "test": set(test_keys),
    }
    return {
        name: np.flatnonzero(keys.isin(values).to_numpy()).astype(int).tolist()
        for name, values in split_keys.items()
    }


def random_indices(row_count: int, seed: int) -> dict[str, list[int]]:
    rng = np.random.default_rng(seed)
    order = rng.permutation(row_count)
    train_end = int(row_count * 0.80)
    validation_end = train_end + int(row_count * 0.10)
    return {
        "train": np.sort(order[:train_end]).astype(int).tolist(),
        "validation": np.sort(order[train_end:validation_end]).astype(int).tolist(),
        "test": np.sort(order[validation_end:]).astype(int).tolist(),
    }


def split_metadata(frame: pd.DataFrame, indices: dict[str, list[int]], entity_column: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "row_counts": {name: len(rows) for name, rows in indices.items()},
        "rows": indices,
    }
    if entity_column:
        keys = frame[entity_column].astype(str)
        entities = {name: set(keys.iloc[rows]) for name, rows in indices.items()}
        result["unique_entities"] = {name: len(values) for name, values in entities.items()}
        result["test_train_entity_overlap"] = sorted(entities["test"] & entities["train"])
    return result


def write_splits(frame: pd.DataFrame) -> None:
    splits = {
        "seed": SEED,
        "ratios": {"train": 0.8, "validation": 0.1, "test": 0.1},
        "index_basis": "zero-based row indexes in data/processed/davis_clean.csv",
        "row_count": len(frame),
        "splits": {
            "random": split_metadata(frame, random_indices(len(frame), SEED)),
            "cold_protein": split_metadata(frame, grouped_indices(frame, "sequence", SEED), "sequence"),
            "cold_drug": split_metadata(frame, grouped_indices(frame, "drug_id", SEED), "drug_id"),
        },
    }
    SPLITS_PATH.write_text(json.dumps(splits, indent=2), encoding="utf-8")


def main() -> None:
    if not RAW_PATH.exists():
        raise FileNotFoundError(f"Raw Davis CSV not found: {RAW_PATH}. Run src/data/fetch_davis.py first.")
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    initialize_reports()
    frame = normalize_columns(pd.read_csv(RAW_PATH))
    counts: list[dict[str, Any]] = []
    print(f"Raw input rows: {len(frame):,}")

    before = len(frame)
    frame = frame.dropna(subset=["Drug", "Target", "Y"]).copy()
    record_step(counts, "1. Drop null Drug/Target/Y", before, len(frame))

    before = len(frame)
    frame = canonicalize_smiles(frame)
    record_step(counts, "2. Canonicalize SMILES", before, len(frame))

    before = len(frame)
    frame, merged_groups = deduplicate(frame)
    record_step(counts, "3. Deduplicate canonical_smiles + Target", before, len(frame), merged_groups=merged_groups)

    before = len(frame)
    frame = filter_sequences(frame)
    record_step(counts, "4. Drop nonstandard protein sequences", before, len(frame))

    before = len(frame)
    frame, raw_units, conversion = convert_and_filter_corrupt_y(frame)
    record_step(counts, "5. Convert Y to pKd and drop outside [3, 12]", before, len(frame))

    before = len(frame)
    frame["is_fill"] = frame["Y"].astype(float).round(1).eq(5.0)
    record_step(counts, "6. Add is_fill = (round(pKd, 1) == 5.0)", before, len(frame))

    frame = frame.rename(columns={
        "Drug_ID": "drug_id",
        "canonical_smiles": "smiles",
        "Target_ID": "target_id",
        "Target": "sequence",
        "Y": "y",
    })
    frame = frame[["drug_id", "smiles", "target_id", "sequence", "y", "is_fill"]].reset_index(drop=True)
    frame.to_csv(CLEAN_PATH, index=False)
    write_splits(frame)

    report = make_report(frame, counts, raw_units, conversion)
    REPORT_PATH.write_text(report, encoding="utf-8")
    print("\n" + report, end="")
    print(f"Saved clean data: {CLEAN_PATH}")
    print(f"Saved splits: {SPLITS_PATH}")
    print(f"Saved report: {REPORT_PATH}")
    print(f"Removal logs: {REPORT_DIR}")


if __name__ == "__main__":
    try:
        main()
    except StopCleaning as error:
        sys.exit(2)
