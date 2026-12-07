"""Incrementally import selected ChEMBL targets and their pChEMBL activities."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT.parent
sys.path.insert(0, str(ROOT))

from app.db import DB_PATH, init_db  # noqa: E402
from scripts.chembl_api import ChEMBLApiClient, ChEMBLRequestError  # noqa: E402


UNIPROT_API = "https://rest.uniprot.org/uniprotkb"
ACTIVITY_PAGE_SIZE = 1000
MOLECULE_BATCH_SIZE = 100


def safe_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def safe_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def ensure_activity_import_schema(connection: sqlite3.Connection) -> None:
    compound_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(compounds)")
    }
    if "chembl_properties_checked" not in compound_columns:
        connection.execute(
            "ALTER TABLE compounds ADD COLUMN "
            "chembl_properties_checked INTEGER NOT NULL DEFAULT 0"
        )
    columns = {
        row[1] for row in connection.execute("PRAGMA table_info(activities)")
    }
    if "chembl_activity_id" not in columns:
        connection.execute("ALTER TABLE activities ADD COLUMN chembl_activity_id INTEGER")
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_activities_chembl_activity_id
        ON activities(chembl_activity_id)
        WHERE chembl_activity_id IS NOT NULL
        """
    )
    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_activities_protein_pchembl
        ON activities(protein_id, pchembl_value)
        """
    )
    connection.commit()


def load_targets(path: Path) -> list[dict]:
    if not path.is_file():
        raise FileNotFoundError(
            f"Target selection file not found: {path}. "
            "Run select_chembl_targets.py to create it."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    targets = data.get("targets") if isinstance(data, dict) else data
    if not isinstance(targets, list) or not targets:
        raise ValueError(f"No targets found in {path}.")
    target_ids = [item.get("target_chembl_id") for item in targets]
    if any(not target_id for target_id in target_ids):
        raise ValueError(f"Every target in {path} must have target_chembl_id.")
    if len(set(target_ids)) != len(target_ids):
        raise ValueError(f"Duplicate target_chembl_id values found in {path}.")
    return targets


def load_checkpoint(path: Path, target_ids: list[str]) -> dict:
    if path.exists():
        checkpoint = json.loads(path.read_text(encoding="utf-8"))
        if checkpoint.get("target_ids") != target_ids:
            raise ValueError(
                "The target selection differs from the saved import checkpoint. "
                "Use another --checkpoint path to start a separate import."
            )
        return checkpoint
    return {
        "schema_version": 1,
        "target_ids": target_ids,
        "targets": {
            target_id: {
                "target_loaded": False,
                "next_activity_id": None,
                "complete": False,
                "enrichment_warnings": [],
                "last_error": None,
            }
            for target_id in target_ids
        },
    }


def save_checkpoint(path: Path, checkpoint: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    temporary_path.write_text(
        json.dumps(checkpoint, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    temporary_path.replace(path)


def get_target_metadata(
    client: ChEMBLApiClient,
    target_id: str,
    state: dict,
    selection_target: dict,
) -> tuple[dict, str | None, str | None, str | None]:
    try:
        response = client.get_json(f"target/{target_id}.json")
        target = response.get("target", response)
    except ChEMBLRequestError as error:
        warning = f"Target detail request failed for {target_id}: {error}"
        state["enrichment_warnings"].append(warning)
        print(f"warning: {warning}; trying paginated target listing", flush=True)
        try:
            target = find_target_in_listing(client, target_id)
        except ChEMBLRequestError as listing_error:
            warning = f"Target listing fallback failed for {target_id}: {listing_error}"
            state["enrichment_warnings"].append(warning)
            print(f"warning: {warning}", flush=True)
            target = None
        if target is None:
            target = {
                "target_chembl_id": target_id,
                "pref_name": selection_target.get("pref_name"),
                "organism": selection_target.get("organism"),
                "target_type": selection_target.get("target_type"),
                "target_components": [],
            }
            warning = (
                f"Using recorded selection metadata only for {target_id}; "
                "UniProt, PDB, and FASTA enrichment are unavailable."
            )
            state["enrichment_warnings"].append(warning)
            print(f"warning: {warning}", flush=True)
    components = target.get("target_components") or []
    uniprot_id = None
    pdb_id = None
    for component in components:
        uniprot_id = uniprot_id or component.get("accession")
        for xref in component.get("target_component_xrefs") or []:
            if xref.get("xref_src_db") == "PDB" and not pdb_id:
                pdb_id = xref.get("xref_id")

    fasta = None
    if uniprot_id:
        try:
            fasta = client.get_text(f"{UNIPROT_API}/{uniprot_id}.fasta").strip()
        except ChEMBLRequestError as error:
            if error.status_code != 404:
                warning = f"FASTA request failed for {target_id} ({uniprot_id}): {error}"
                state["enrichment_warnings"].append(warning)
                print(f"warning: {warning}", flush=True)
    return target, uniprot_id, pdb_id, fasta


def find_target_in_listing(
    client: ChEMBLApiClient,
    target_id: str,
    page_size: int = 100,
) -> dict | None:
    offset = 0
    total_count = None
    while total_count is None or offset < total_count:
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
            return None
        for target in targets:
            if target.get("target_chembl_id") == target_id:
                return target
        total_count = safe_int((page.get("page_meta") or {}).get("total_count"))
        last_id = targets[-1].get("target_chembl_id")
        if last_id and last_id > target_id:
            return None
        offset += len(targets)
    return None


def upsert_target(
    connection: sqlite3.Connection,
    target_id: str,
    target: dict,
    uniprot_id: str | None,
    pdb_id: str | None,
    fasta: str | None,
) -> tuple[int, int]:
    before = connection.total_changes
    connection.execute(
        """
        INSERT OR IGNORE INTO proteins
          (chembl_id, name, organism, target_type, uniprot_id, pdb_id, fasta)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            target_id,
            target.get("pref_name") or target_id,
            target.get("organism"),
            target.get("target_type"),
            uniprot_id,
            pdb_id,
            fasta,
        ),
    )
    added = connection.total_changes - before
    connection.execute(
        """
        UPDATE proteins SET
          name = ?,
          organism = COALESCE(?, organism),
          target_type = COALESCE(?, target_type),
          uniprot_id = COALESCE(?, uniprot_id),
          pdb_id = COALESCE(?, pdb_id),
          fasta = COALESCE(?, fasta)
        WHERE chembl_id = ?
        """,
        (
            target.get("pref_name") or target_id,
            target.get("organism"),
            target.get("target_type"),
            uniprot_id,
            pdb_id,
            fasta,
            target_id,
        ),
    )
    return added, int(not added)


def _chunks(items: list[str], size: int):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def get_molecule_properties(
    client: ChEMBLApiClient,
    molecule_ids: list[str],
) -> dict[str, dict]:
    properties: dict[str, dict] = {}
    if not molecule_ids:
        return properties
    print(
        f"fetch molecule metadata count={len(molecule_ids)}",
        flush=True,
    )
    try:
        response = client.get_json(
            "molecule.json",
            {
                "molecule_chembl_id__in": ",".join(molecule_ids),
                "limit": len(molecule_ids),
            },
        )
    except ChEMBLRequestError as error:
        if len(molecule_ids) == 1 or error.status_code not in (None, 500):
            raise
        midpoint = len(molecule_ids) // 2
        print(
            f"molecule metadata batch failed for {len(molecule_ids)} IDs; "
            "retrying as smaller batches",
            flush=True,
        )
        properties.update(get_molecule_properties(client, molecule_ids[:midpoint]))
        properties.update(get_molecule_properties(client, molecule_ids[midpoint:]))
        return properties
    for molecule in response.get("molecules") or []:
        properties[molecule["molecule_chembl_id"]] = {
            "molecule": molecule,
            "properties": molecule.get("molecule_properties") or {},
        }
    return properties


def upsert_compounds(
    connection: sqlite3.Connection,
    client: ChEMBLApiClient,
    activities: list[dict],
) -> tuple[dict[str, int], int, int]:
    compound_data: dict[str, tuple[str | None, str | None]] = {}
    for activity in activities:
        molecule_id = activity.get("molecule_chembl_id")
        if molecule_id:
            current = compound_data.get(molecule_id, (None, None))
            compound_data[molecule_id] = (
                current[0] or activity.get("molecule_pref_name"),
                current[1] or activity.get("canonical_smiles"),
            )
    molecule_ids = list(compound_data)
    if not molecule_ids:
        return {}, 0, 0

    placeholders = ",".join("?" for _ in molecule_ids)
    existing_rows = connection.execute(
        f"""
        SELECT chembl_id, molecular_weight, alogp, max_phase, ro5_violations,
               chembl_properties_checked
        FROM compounds WHERE chembl_id IN ({placeholders})
        """,
        molecule_ids,
    ).fetchall()
    existing = {row[0]: row[1:] for row in existing_rows}
    added = skipped = 0
    for molecule_batch in _chunks(molecule_ids, MOLECULE_BATCH_SIZE):
        property_ids = [
            molecule_id
            for molecule_id in molecule_batch
            if molecule_id not in existing
            or not existing[molecule_id][-1]
        ]
        properties = get_molecule_properties(client, property_ids)
        checked_ids = set(property_ids)
        before = connection.total_changes
        connection.executemany(
            """
            INSERT OR IGNORE INTO compounds (chembl_id, name, smiles)
            VALUES (?, ?, ?)
            """,
            [
                (molecule_id, *compound_data[molecule_id])
                for molecule_id in molecule_batch
            ],
        )
        batch_added = connection.total_changes - before
        added += batch_added
        skipped += len(molecule_batch) - batch_added

        updates = []
        for molecule_id in molecule_batch:
            name, smiles = compound_data[molecule_id]
            molecule_info = properties.get(molecule_id, {})
            molecule = molecule_info.get("molecule") or {}
            values = molecule_info.get("properties") or {}
            updates.append(
                (
                    name or molecule.get("pref_name"),
                    smiles,
                    safe_float(values.get("full_mwt")),
                    safe_float(values.get("alogp")),
                    str(molecule["max_phase"])
                    if molecule.get("max_phase") is not None
                    else None,
                    safe_int(values.get("num_ro5_violations")),
                    int(molecule_id in checked_ids),
                    molecule_id,
                )
            )
        connection.executemany(
            """
            UPDATE compounds SET
              name = COALESCE(name, ?),
              smiles = COALESCE(smiles, ?),
              molecular_weight = COALESCE(molecular_weight, ?),
              alogp = COALESCE(alogp, ?),
              max_phase = COALESCE(max_phase, ?),
              ro5_violations = COALESCE(ro5_violations, ?),
              chembl_properties_checked = CASE
                WHEN ? = 1 THEN 1 ELSE chembl_properties_checked
              END
            WHERE chembl_id = ?
            """,
            updates,
        )
        # Keep completed lookups across retries if a later batch has a network error.
        connection.commit()
    compound_rows = connection.execute(
        f"SELECT chembl_id, id FROM compounds WHERE chembl_id IN ({placeholders})",
        molecule_ids,
    ).fetchall()
    return {row[0]: row[1] for row in compound_rows}, added, skipped


def insert_activities(
    connection: sqlite3.Connection,
    protein_id: int,
    activities: list[dict],
    compound_ids: dict[str, int],
) -> tuple[int, int]:
    eligible = 0
    added = 0
    for activity in activities:
        molecule_id = activity.get("molecule_chembl_id")
        compound_id = compound_ids.get(molecule_id)
        pchembl = safe_float(activity.get("pchembl_value"))
        if compound_id is None or pchembl is None:
            continue
        eligible += 1
        values = (
            compound_id,
            protein_id,
            activity.get("assay_chembl_id"),
            activity.get("assay_description"),
            activity.get("assay_type"),
            activity.get("target_organism"),
            activity.get("assay_variant_mutation"),
            activity.get("standard_type"),
            activity.get("standard_relation"),
            safe_float(activity.get("standard_value")),
            activity.get("standard_units"),
            pchembl,
            safe_int(activity.get("document_year")),
            activity.get("document_journal"),
            safe_int(activity.get("activity_id")),
        )
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO activities (
              compound_id, protein_id, assay_chembl_id, assay_description,
              assay_type, assay_organism, variant_mutation, standard_type,
              standard_relation, standard_value, standard_units, pchembl_value,
              document_year, document_journal, chembl_activity_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            values,
        )
        if cursor.rowcount:
            added += 1
            continue

        external_id = values[-1]
        if external_id is not None:
            existing = connection.execute(
                """
                SELECT id FROM activities
                WHERE compound_id = ? AND protein_id = ?
                  AND assay_chembl_id IS ? AND standard_type IS ?
                  AND standard_relation IS ? AND standard_value IS ?
                LIMIT 1
                """,
                (
                    compound_id,
                    protein_id,
                    values[2],
                    values[7],
                    values[8],
                    values[9],
                ),
            ).fetchone()
            if existing:
                connection.execute(
                    """
                    UPDATE activities SET chembl_activity_id = ?
                    WHERE id = ? AND chembl_activity_id IS NULL
                    """,
                    (external_id, existing[0]),
                )
    return added, eligible - added


def process_target_metadata(
    connection: sqlite3.Connection,
    client: ChEMBLApiClient,
    target_id: str,
    state: dict,
    selection_target: dict,
) -> tuple[int, int]:
    target, uniprot_id, pdb_id, fasta = get_target_metadata(
        client,
        target_id,
        state,
        selection_target,
    )
    before = connection.total_changes
    connection.execute("BEGIN")
    target_added, target_skipped = upsert_target(
        connection,
        target_id,
        target,
        uniprot_id,
        pdb_id,
        fasta,
    )
    connection.commit()
    state["target_loaded"] = True
    state["target_added"] = target_added
    state["target_skipped"] = target_skipped
    state["target_change_count"] = connection.total_changes - before
    state["last_error"] = None
    return target_added, target_skipped


def process_activity_page(
    connection: sqlite3.Connection,
    client: ChEMBLApiClient,
    target_id: str,
    state: dict,
    page_size: int,
) -> dict:
    cursor = state.get("next_activity_id")
    params = {
        "target_chembl_id": target_id,
        "pchembl_value__isnull": "false",
        "order_by": "activity_id",
        "limit": page_size,
    }
    if cursor is not None:
        params["activity_id__gt"] = cursor
    response = client.get_json("activity.json", params)
    activities = response.get("activities") or []
    page_meta = response.get("page_meta") or {}
    if not activities:
        state["complete"] = True
        state["last_error"] = None
        return {
            "cursor_after": cursor,
            "fetched": 0,
            "compounds_added": 0,
            "compounds_skipped": 0,
            "activities_added": 0,
            "activities_skipped": 0,
            "complete": True,
        }

    protein = connection.execute(
        "SELECT id FROM proteins WHERE chembl_id = ?",
        (target_id,),
    ).fetchone()
    if not protein:
        raise RuntimeError(f"Target metadata missing before activity import: {target_id}")

    connection.execute("BEGIN")
    try:
        compound_ids, compounds_added, compounds_skipped = upsert_compounds(
            connection,
            client,
            activities,
        )
        activities_added, activities_skipped = insert_activities(
            connection,
            protein[0],
            activities,
            compound_ids,
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise

    activity_ids = [safe_int(activity.get("activity_id")) for activity in activities]
    if any(activity_id is None for activity_id in activity_ids):
        raise ValueError(f"ChEMBL omitted activity_id for target {target_id}.")
    next_cursor = max(activity_ids)
    if cursor is not None and next_cursor <= cursor:
        raise ValueError(f"ChEMBL activity cursor did not advance for {target_id}.")
    has_next = bool(page_meta.get("next")) if page_meta else len(activities) == page_size
    state["next_activity_id"] = next_cursor
    state["complete"] = not has_next
    state["last_error"] = None
    return {
        "cursor_after": next_cursor,
        "fetched": len(activities),
        "compounds_added": compounds_added,
        "compounds_skipped": compounds_skipped,
        "activities_added": activities_added,
        "activities_skipped": activities_skipped,
        "complete": state["complete"],
    }


def run_import(
    connection: sqlite3.Connection,
    client: ChEMBLApiClient,
    targets: list[dict],
    checkpoint: dict,
    checkpoint_path: Path,
    max_pages: int,
    max_targets: int,
    page_size: int,
) -> dict:
    if max_pages < 1 or max_targets < 1 or page_size < 1:
        raise ValueError("Page, target, and page-size limits must be positive.")
    ensure_activity_import_schema(connection)
    for target_id, state in checkpoint["targets"].items():
        legacy_offset = safe_int(state.get("next_activity_offset")) or 0
        if (
            not state.get("complete")
            and state.get("next_activity_id") is None
            and legacy_offset > 0
        ):
            row = connection.execute(
                """
                SELECT MAX(a.chembl_activity_id)
                FROM activities a JOIN proteins p ON p.id = a.protein_id
                WHERE p.chembl_id = ? AND a.chembl_activity_id IS NOT NULL
                """,
                (target_id,),
            ).fetchone()
            if not row or row[0] is None:
                raise RuntimeError(
                    f"Cannot safely resume {target_id}: no saved ChEMBL activity ID "
                    "was found for its legacy offset checkpoint."
                )
            state["next_activity_id"] = int(row[0])
            state["next_activity_offset"] = 0
    save_checkpoint(checkpoint_path, checkpoint)
    result = {
        "pages": 0,
        "targets_completed": 0,
        "compounds_added": 0,
        "compounds_skipped": 0,
        "activities_added": 0,
        "activities_skipped": 0,
        "failed_targets": [],
    }
    targets_touched = 0
    states = checkpoint["targets"]
    for target in targets:
        target_id = target["target_chembl_id"]
        state = states[target_id]
        if state["complete"]:
            continue
        if targets_touched >= max_targets or result["pages"] >= max_pages:
            break
        targets_touched += 1
        if not state["target_loaded"]:
            try:
                added, skipped = process_target_metadata(
                    connection,
                    client,
                    target_id,
                    state,
                    target,
                )
            except ChEMBLRequestError as error:
                state["last_error"] = f"Target metadata: {error}"
                result["failed_targets"].append(target_id)
                save_checkpoint(checkpoint_path, checkpoint)
                print(
                    f"error target={target_id} stage=metadata; "
                    "checkpoint saved, continuing with next target",
                    flush=True,
                )
                continue
            print(
                f"target {target_id}: protein_added={added} protein_skipped={skipped}",
                flush=True,
            )
            save_checkpoint(checkpoint_path, checkpoint)

        while not state["complete"] and result["pages"] < max_pages:
            print(
                f"fetch target={target_id} activity_id_after="
                f"{state.get('next_activity_id')} page_size={page_size}",
                flush=True,
            )
            try:
                page_result = process_activity_page(
                    connection,
                    client,
                    target_id,
                    state,
                    page_size,
                )
            except ChEMBLRequestError as error:
                state["last_error"] = (
                    f"Activity cursor {state.get('next_activity_id')}: {error}"
                )
                result["failed_targets"].append(target_id)
                save_checkpoint(checkpoint_path, checkpoint)
                print(
                    f"error target={target_id} stage=activities "
                    f"cursor={state.get('next_activity_id')}: {error}; "
                    "checkpoint saved, continuing with next target",
                    flush=True,
                )
                break
            result["pages"] += 1
            result["compounds_added"] += page_result["compounds_added"]
            result["compounds_skipped"] += page_result["compounds_skipped"]
            result["activities_added"] += page_result["activities_added"]
            result["activities_skipped"] += page_result["activities_skipped"]
            save_checkpoint(checkpoint_path, checkpoint)
            print(
                f"progress target={target_id} activity_id_after="
                f"{page_result['cursor_after']} "
                f"fetched={page_result['fetched']:,} "
                f"compounds_added={page_result['compounds_added']:,} "
                f"compounds_skipped={page_result['compounds_skipped']:,} "
                f"activities_added={page_result['activities_added']:,} "
                f"activities_skipped={page_result['activities_skipped']:,} "
                f"complete={page_result['complete']}",
                flush=True,
            )
        if state["complete"]:
            result["targets_completed"] += 1
        if result["pages"] >= max_pages:
            break
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import pChEMBL activities for the saved target selection."
    )
    parser.add_argument(
        "--targets-file",
        type=Path,
        default=PROJECT_ROOT / "docs" / "target_selection.json",
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=ROOT / "data" / "chembl_import_checkpoint.json",
    )
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--max-pages", type=int, default=20)
    parser.add_argument("--page-size", type=int, default=ACTIVITY_PAGE_SIZE)
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--retries", type=int, default=5)
    args = parser.parse_args()

    targets = load_targets(args.targets_file)
    target_ids = [target["target_chembl_id"] for target in targets]
    checkpoint = load_checkpoint(args.checkpoint, target_ids)
    init_db()
    connection = sqlite3.connect(DB_PATH)
    connection.execute("PRAGMA foreign_keys=ON")
    try:
        client = ChEMBLApiClient(delay_seconds=args.delay, retries=args.retries)
        result = run_import(
            connection,
            client,
            targets,
            checkpoint,
            args.checkpoint,
            args.max_pages,
            args.batch_size,
            args.page_size,
        )
    finally:
        connection.close()

    completed = sum(
        int(state["complete"])
        for state in checkpoint["targets"].values()
    )
    persisted_failures = [
        target_id
        for target_id, state in checkpoint["targets"].items()
        if state.get("last_error")
    ]
    print(
        f"batch complete: targets_completed_this_run={result['targets_completed']:,} "
        f"selection_progress={completed:,}/{len(targets):,} "
        f"pages={result['pages']:,} "
        f"compounds_added={result['compounds_added']:,} "
        f"compounds_skipped={result['compounds_skipped']:,} "
        f"activities_added={result['activities_added']:,} "
        f"activities_skipped={result['activities_skipped']:,} "
        f"failed_targets_this_run={len(set(result['failed_targets'])):,} "
        f"targets_with_persisted_errors={len(persisted_failures):,}",
        flush=True,
    )


if __name__ == "__main__":
    main()
