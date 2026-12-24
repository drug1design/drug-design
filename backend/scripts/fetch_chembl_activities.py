"""Download human target-activity records from the ChEMBL web API.

The repository's SQLite snapshot carries 120 targets. ChEMBL_37 holds 18,552,
and about 3.36 million human activity records with a pChEMBL value. This script
pulls a slice of that into a compact CSV so ``build_activity_dataset.py`` can
merge it like any other source.

It walks two endpoints:

* ``activity`` for records that carry a pChEMBL value, which is already the
  -log10 molar scale the dataset uses. This part works: about 1,000 rows every
  30 seconds.
* ``target`` for the amino-acid sequence of each target the activities name.
  **This part is currently a dead end.** On ChEMBL_37 the ``target`` resource
  returns ``target_components`` without a ``sequence`` field, and the endpoint
  answers in roughly 13 seconds per target even when ids are batched, so a few
  hundred targets exceed any reasonable run. Until a sequence source is wired
  in - UniProt by accession is the obvious one - the downloaded activities
  cannot join ``build_activity_dataset.py``, which keys every pair on the
  target sequence. The activity pull is kept because it is the slow half and it
  is resumable.

Pagination is by offset and each page of 1,000 records takes several seconds,
so the pull is bounded by ``--max-activities`` and writes incrementally: an
interrupted run leaves a usable file, and rerunning with the same output path
resumes from the row count already there.

Only public, unauthenticated endpoints are used, and the script sends a generic
client name rather than anything identifying.
"""

from __future__ import annotations

import argparse
import csv
import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ACTIVITIES = ROOT / "data" / "chembl_api" / "human_activities.csv"
DEFAULT_TARGETS = ROOT / "data" / "chembl_api" / "human_targets.csv"

BASE = "https://www.ebi.ac.uk/chembl/api/data"
PAGE_SIZE = 1000
USER_AGENT = "drug-design-dataset-builder/1.0"
RETRIES = 4
BACKOFF_SECONDS = 5


def fetch(path: str, params: dict):
    """GET one API page, retrying transient failures with a growing backoff."""
    url = f"{BASE}/{path}.json?" + urllib.parse.urlencode(params)
    last_error = None
    for attempt in range(RETRIES):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                return json.loads(response.read().decode("utf-8"))
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            http.client.HTTPException,
            TimeoutError,
            ConnectionError,
            OSError,
            json.JSONDecodeError,
        ) as error:
            # Truncated pages (IncompleteRead) are common on the larger
            # endpoints and are retried like any other transient failure.
            last_error = error
            if attempt == RETRIES - 1:
                break
            time.sleep(BACKOFF_SECONDS * (attempt + 1))
    raise RuntimeError(f"ChEMBL request failed after {RETRIES} attempts: {url}: {last_error}")


def download_target_sequences(target_ids, output: Path):
    """Write one amino-acid sequence per target, looked up in batches by id.

    Only the targets that the activity pull actually produced are fetched. A
    full scan of all 18,552 targets would move several hundred megabytes of
    component metadata for targets the dataset never references.
    """
    output.parent.mkdir(parents=True, exist_ok=True)
    ids = sorted(target_ids)
    written = 0
    batch_size = 50
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["target_chembl_id", "pref_name", "sequence"])
        for start in range(0, len(ids), batch_size):
            batch = ids[start:start + batch_size]
            payload = fetch(
                "target",
                {
                    "target_chembl_id__in": ",".join(batch),
                    "limit": batch_size,
                },
            )
            for target in payload.get("targets", []):
                if target.get("target_type") != "SINGLE PROTEIN":
                    continue
                sequence = next(
                    (
                        component.get("sequence")
                        for component in target.get("target_components", [])
                        if component.get("sequence")
                    ),
                    None,
                )
                if not sequence:
                    continue
                writer.writerow([target.get("target_chembl_id"), target.get("pref_name"), sequence])
                written += 1
            handle.flush()
            print(f"targets: {written} sequences from {start + len(batch)} of {len(ids)} ids", flush=True)
    return written


def existing_rows(path: Path) -> int:
    if not path.is_file():
        return 0
    with path.open(encoding="utf-8", newline="") as handle:
        return max(sum(1 for _ in handle) - 1, 0)


def download_activities(output: Path, max_activities: int):
    """Append pChEMBL-valued human activity records, resuming where it left off."""
    output.parent.mkdir(parents=True, exist_ok=True)
    already = existing_rows(output)
    if already >= max_activities:
        print(f"activities: {already} rows already present, nothing to do", flush=True)
        return already
    mode = "a" if already else "w"
    # Offsets are stable only because the query is ordered server-side by id;
    # resuming from the row count is approximate, which is fine for a merge that
    # collapses duplicate pairs anyway.
    offset = already
    started = time.time()
    with output.open(mode, encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if not already:
            writer.writerow(["target_chembl_id", "canonical_smiles", "pchembl_value", "standard_type"])
        written = already
        while written < max_activities:
            payload = fetch(
                "activity",
                {
                    "pchembl_value__isnull": "false",
                    "target_organism": "Homo sapiens",
                    "only": "canonical_smiles,target_chembl_id,pchembl_value,standard_type",
                    "limit": PAGE_SIZE,
                    "offset": offset,
                },
            )
            activities = payload.get("activities", [])
            if not activities:
                break
            for activity in activities:
                smiles = activity.get("canonical_smiles")
                target = activity.get("target_chembl_id")
                value = activity.get("pchembl_value")
                if not smiles or not target or value in (None, ""):
                    continue
                writer.writerow([target, smiles, value, activity.get("standard_type")])
                written += 1
            handle.flush()
            offset += PAGE_SIZE
            total = payload.get("page_meta", {}).get("total_count")
            elapsed = time.time() - started
            print(
                f"activities: {written} written, offset {offset} of {total}, "
                f"{elapsed / 60:.1f} min elapsed",
                flush=True,
            )
            if total is not None and offset >= total:
                break
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--activities-output", type=Path, default=DEFAULT_ACTIVITIES)
    parser.add_argument("--targets-output", type=Path, default=DEFAULT_TARGETS)
    parser.add_argument(
        "--max-activities",
        type=int,
        default=200_000,
        help="Stop after this many activity rows; the pull is resumable.",
    )
    parser.add_argument("--skip-targets", action="store_true")
    parser.add_argument("--skip-activities", action="store_true")
    args = parser.parse_args()

    status = fetch("status", {})
    print(
        f"ChEMBL {status.get('chembl_db_version')} released {status.get('chembl_release_date')}: "
        f"{status.get('targets')} targets, {status.get('activities')} activities",
        flush=True,
    )

    if not args.skip_activities:
        count = download_activities(args.activities_output, args.max_activities)
        print(f"wrote {count} activity rows to {args.activities_output}", flush=True)

    if not args.skip_targets:
        if not args.activities_output.is_file():
            print("no activity file, so no target ids to look up", flush=True)
            return
        with args.activities_output.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            target_ids = {row["target_chembl_id"] for row in reader if row.get("target_chembl_id")}
        print(f"looking up sequences for {len(target_ids)} distinct targets", flush=True)
        count = download_target_sequences(target_ids, args.targets_output)
        print(f"wrote {count} target sequences to {args.targets_output}", flush=True)


if __name__ == "__main__":
    main()
