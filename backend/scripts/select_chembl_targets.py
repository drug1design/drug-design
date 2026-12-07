"""Select a deterministic, threshold-based set of human ChEMBL targets."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

from scripts.chembl_api import ChEMBLApiClient  # noqa: E402
from app.db import DB_PATH  # noqa: E402


def save_checkpoint(path: Path, checkpoint: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(checkpoint, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_path.replace(path)


def load_existing_targets(database_path: Path) -> list[dict]:
    if not database_path.is_file():
        raise FileNotFoundError(f"Project database not found: {database_path}")
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            """
            SELECT chembl_id, name, organism, target_type
            FROM proteins ORDER BY chembl_id
            """
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()


def activity_count(client: ChEMBLApiClient, target_id: str) -> int:
    response = client.get_json(
        "activity.json",
        {
            "target_chembl_id": target_id,
            "pchembl_value__isnull": "false",
            "limit": 1,
        },
    )
    page_meta = response.get("page_meta") or {}
    if page_meta.get("total_count") is None:
        raise ValueError(f"ChEMBL response omitted activity count for {target_id}.")
    return int(page_meta["total_count"])


def new_checkpoint(
    existing_targets: list[dict],
    minimum_pchembl_activities: int,
    qualifying_limit: int,
) -> dict:
    return {
        "schema_version": 1,
        "criteria": {
            "minimum_pchembl_activities": minimum_pchembl_activities,
            "qualifying_limit": qualifying_limit,
        },
        "existing_targets": existing_targets,
        "existing_index": 0,
        "activity_counts": {},
        "qualifying_targets": [],
        "target_offset": 0,
        "page_index": 0,
        "processed_candidates": 0,
        "complete": False,
    }


def load_or_create_checkpoint(
    path: Path,
    existing_targets: list[dict],
    minimum_pchembl_activities: int,
    qualifying_limit: int,
) -> dict:
    if not path.exists():
        return new_checkpoint(
            existing_targets,
            minimum_pchembl_activities,
            qualifying_limit,
        )
    checkpoint = json.loads(path.read_text(encoding="utf-8"))
    expected_criteria = {
        "minimum_pchembl_activities": minimum_pchembl_activities,
        "qualifying_limit": qualifying_limit,
    }
    if checkpoint.get("criteria") != expected_criteria:
        raise ValueError(
            "Selection criteria differ from the saved checkpoint. "
            "Choose a new --checkpoint path to start a separate selection."
        )
    if checkpoint.get("existing_targets") != existing_targets:
        raise ValueError(
            "The database target baseline differs from the saved checkpoint. "
            "Choose a new --checkpoint path to select from the current baseline."
        )
    return checkpoint


def _record_qualifying_target(checkpoint: dict, target: dict, count: int) -> None:
    target_id = target.get("target_chembl_id")
    if not target_id:
        return
    selected_ids = {
        item["target_chembl_id"]
        for item in checkpoint["qualifying_targets"]
    }
    if count >= checkpoint["criteria"]["minimum_pchembl_activities"] and target_id not in selected_ids:
        checkpoint["qualifying_targets"].append(
            {
                "target_chembl_id": target_id,
                "pref_name": target.get("pref_name") or target_id,
                "organism": target.get("organism"),
                "target_type": target.get("target_type"),
                "pchembl_activity_count": count,
            }
        )


def write_selection(
    checkpoint: dict,
    json_path: Path,
    csv_path: Path,
) -> list[dict]:
    qualifying_targets = checkpoint["qualifying_targets"][
        : checkpoint["criteria"]["qualifying_limit"]
    ]
    qualifying = {
        item["target_chembl_id"]: item
        for item in qualifying_targets
    }
    existing = {
        item["chembl_id"]: item
        for item in checkpoint["existing_targets"]
    }
    selected: dict[str, dict] = {}
    for target_id, target in qualifying.items():
        selected[target_id] = {
            "target_chembl_id": target_id,
            "pref_name": target["pref_name"],
            "organism": target.get("organism"),
            "target_type": target.get("target_type"),
            "pchembl_activity_count": target["pchembl_activity_count"],
            "selection_basis": "activity_threshold",
            "pharmacological_class": None,
        }
    for target_id, target in existing.items():
        current = selected.get(target_id)
        if current:
            current["selection_basis"] = "activity_threshold+existing_database"
        else:
            selected[target_id] = {
                "target_chembl_id": target_id,
                "pref_name": target.get("name") or target_id,
                "organism": target.get("organism"),
                "target_type": target.get("target_type"),
                "pchembl_activity_count": checkpoint["activity_counts"].get(target_id),
                "selection_basis": "existing_database_retained",
                "pharmacological_class": None,
            }

    targets = [selected[target_id] for target_id in sorted(selected)]
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(
            {
                "selection_criteria": checkpoint["criteria"],
                "target_count": len(targets),
                "target_classification_note": (
                    "The ChEMBL target endpoint does not expose a reliable "
                    "pharmacological class field; no class was inferred."
                ),
                "targets": targets,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "target_chembl_id",
        "pref_name",
        "organism",
        "target_type",
        "pchembl_activity_count",
        "selection_basis",
        "pharmacological_class",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(targets)
    return targets


def select_targets(
    client: ChEMBLApiClient,
    checkpoint: dict,
    checkpoint_path: Path,
    batch_size: int,
    page_size: int,
) -> bool:
    if batch_size < 1:
        raise ValueError("Batch size must be at least one.")
    if page_size < 1:
        raise ValueError("Page size must be at least one.")

    processed_this_run = 0
    counts = checkpoint["activity_counts"]
    existing_targets = checkpoint["existing_targets"]

    while (
        checkpoint["existing_index"] < len(existing_targets)
        and processed_this_run < batch_size
    ):
        existing = existing_targets[checkpoint["existing_index"]]
        target_id = existing["chembl_id"]
        if target_id not in counts:
            counts[target_id] = activity_count(client, target_id)
        checkpoint["existing_index"] += 1
        checkpoint["processed_candidates"] += 1
        processed_this_run += 1
        save_checkpoint(checkpoint_path, checkpoint)

    while (
        len(checkpoint["qualifying_targets"])
        < checkpoint["criteria"]["qualifying_limit"]
        and processed_this_run < batch_size
    ):
        offset = checkpoint["target_offset"]
        page = client.get_json(
            "target.json",
            {
                "target_type": "SINGLE PROTEIN",
                "organism": "Homo sapiens",
                "order_by": "target_chembl_id",
                "limit": page_size,
                "offset": offset,
            },
        )
        targets = page.get("targets") or []
        if not targets:
            break
        page_index = checkpoint["page_index"]
        while page_index < len(targets) and processed_this_run < batch_size:
            if (
                len(checkpoint["qualifying_targets"])
                >= checkpoint["criteria"]["qualifying_limit"]
            ):
                break
            target = targets[page_index]
            target_id = target.get("target_chembl_id")
            if target_id:
                if target_id not in counts:
                    counts[target_id] = activity_count(client, target_id)
                _record_qualifying_target(checkpoint, target, counts[target_id])
            page_index += 1
            checkpoint["page_index"] = page_index
            checkpoint["processed_candidates"] += 1
            processed_this_run += 1
            save_checkpoint(checkpoint_path, checkpoint)
            if processed_this_run % 25 == 0:
                print(
                    f"selection progress batch={processed_this_run:,}/{batch_size:,} "
                    f"qualifying={len(checkpoint['qualifying_targets']):,}/"
                    f"{checkpoint['criteria']['qualifying_limit']:,} "
                    f"candidates={checkpoint['processed_candidates']:,} "
                    f"offset={checkpoint['target_offset']:,}",
                    flush=True,
                )
        if page_index >= len(targets):
            checkpoint["target_offset"] = offset + len(targets)
            checkpoint["page_index"] = 0
            save_checkpoint(checkpoint_path, checkpoint)
        if checkpoint["target_offset"] >= int((page.get("page_meta") or {}).get("total_count", 0)):
            break

    checkpoint["complete"] = (
        checkpoint["existing_index"] >= len(existing_targets)
        and len(checkpoint["qualifying_targets"])
        >= checkpoint["criteria"]["qualifying_limit"]
    )
    save_checkpoint(checkpoint_path, checkpoint)
    return checkpoint["complete"]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Select human SINGLE PROTEIN ChEMBL targets by pChEMBL activity count."
    )
    parser.add_argument("--minimum-pchembl-activities", type=int, default=100)
    parser.add_argument("--qualifying-limit", type=int, default=500)
    parser.add_argument("--batch-size", type=int, default=200)
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--retries", type=int, default=5)
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=ROOT / "data" / "chembl_target_selection_checkpoint.json",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=PROJECT_ROOT / "docs" / "target_selection.json",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=PROJECT_ROOT / "docs" / "target_selection.csv",
    )
    args = parser.parse_args()
    if args.minimum_pchembl_activities < 1 or args.qualifying_limit < 1:
        parser.error("Activity threshold and qualifying target count must be positive.")

    existing_targets = load_existing_targets(DB_PATH)
    checkpoint = load_or_create_checkpoint(
        args.checkpoint,
        existing_targets,
        args.minimum_pchembl_activities,
        args.qualifying_limit,
    )
    client = ChEMBLApiClient(delay_seconds=args.delay, retries=args.retries)
    complete = select_targets(
        client,
        checkpoint,
        args.checkpoint,
        args.batch_size,
        args.page_size,
    )
    if complete:
        targets = write_selection(checkpoint, args.output_json, args.output_csv)
        print(
            f"Selection complete: qualifying="
            f"{min(len(checkpoint['qualifying_targets']), args.qualifying_limit):,} "
            f"total_including_existing={len(targets):,}; "
            f"files={args.output_json} and {args.output_csv}",
            flush=True,
        )
    else:
        print(
            f"Selection checkpoint saved: qualifying="
            f"{len(checkpoint['qualifying_targets']):,}/"
            f"{args.qualifying_limit:,}, existing="
            f"{checkpoint['existing_index']:,}/{len(existing_targets):,}, "
            f"processed_candidates={checkpoint['processed_candidates']:,}. "
            "Run the command again to continue.",
            flush=True,
        )


if __name__ == "__main__":
    main()
