"""Put a scientific name on the targets that arrived with a sequence only.

BindingDB rows carry a target sequence but not always an accession, so 324 of
the loaded targets were stored as "Unnamed BindingDB target <digest>" with no
organism and no structure. Their sequences are real protein constructs, usually
a single domain, so they can be identified from the sequence itself:

1. an exact match, by the CRC64 checksum UniProt indexes every sequence under;
2. otherwise a BLAST search of UniProtKB/Swiss-Prot at the EBI, accepting the
   best hit only when it is at least ``--min-identity`` percent identical over
   at least ``--min-coverage`` of our sequence.

A target that matches gets the entry's accession, protein name and organism;
``fill_target_structures.py`` then gives it a structure like any other target.
Matches are cached in ``data/uniprot_sequence_matches.json``, keyed by
checksum, so a rerun or an ``--offline`` run needs no network.

    python scripts/identify_unnamed_targets.py
    python scripts/identify_unnamed_targets.py --offline
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DB_PATH = ROOT / "data" / "dti.db"
MATCH_CACHE = ROOT / "data" / "uniprot_sequence_matches.json"

UNIPROT_SEARCH = "https://rest.uniprot.org/uniprotkb/search"
BLAST = "https://www.ebi.ac.uk/Tools/services/rest/ncbiblast"
# The EBI asks every client for a contact address; this is the project's, not a
# user's, and nothing else about the caller is sent.
BLAST_EMAIL = "noreply@anthropic.com"
USER_AGENT = "drug-design-dataset-builder/1.0"
WORKERS = 6
POLL_SECONDS = 5
POLL_LIMIT = 60

# CRC64, the checksum UniProt and UniParc index sequences under. It is computed
# over the plain one-letter sequence, as 32-bit halves.
_CRC_POLYNOMIAL = 0xD8000000
_CRC_HIGH: list[int] = []
_CRC_LOW: list[int] = []
for _byte in range(256):
    _low, _high = _byte, 0
    for _ in range(8):
        _bit = _low & 1
        _low >>= 1
        if _high & 1:
            _low |= 1 << 31
        _high >>= 1
        if _bit:
            _high ^= _CRC_POLYNOMIAL
    _CRC_HIGH.append(_high)
    _CRC_LOW.append(_low)


def crc64(sequence: str) -> str:
    low = high = 0
    for character in sequence:
        shifted = (high & 0xFF) << 24
        next_high = high >> 8
        next_low = (low >> 8) | shifted
        index = (low ^ ord(character)) & 0xFF
        high = next_high ^ _CRC_HIGH[index]
        low = next_low ^ _CRC_LOW[index]
    return f"{high:08X}{low:08X}"


def clean(sequence: str | None) -> str:
    return "".join(
        line.strip().upper()
        for line in str(sequence or "").splitlines()
        if line.strip() and not line.startswith(">")
    )


def get(url: str, timeout: int = 60) -> str | None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8")
    except (urllib.error.URLError, OSError, TimeoutError):
        return None


def exact_match(checksum: str) -> dict | None:
    """The UniProtKB entry whose sequence is exactly this one, if there is one."""
    url = f"{UNIPROT_SEARCH}?" + urllib.parse.urlencode(
        {
            "query": f"checksum:{checksum}",
            "fields": "accession,protein_name,organism_name",
            "format": "json",
            "size": 10,
        }
    )
    body = get(url)
    if not body:
        return None
    try:
        results = json.loads(body).get("results", [])
    except json.JSONDecodeError:
        return None
    if not results:
        return None
    def is_reviewed(entry) -> bool:
        # "UniProtKB unreviewed (TrEMBL)" also contains "reviewed", so the
        # unreviewed spelling is what has to be looked for.
        return "unreviewed" not in (entry.get("entryType") or "").lower()

    # A reviewed entry is the better name for the same sequence.
    results.sort(key=lambda entry: not is_reviewed(entry))
    entry = results[0]
    description = entry.get("proteinDescription") or {}
    name = None
    for key in ("recommendedName", "submissionNames"):
        value = description.get(key)
        if isinstance(value, list):
            value = value[0] if value else None
        if value and value.get("fullName", {}).get("value"):
            name = value["fullName"]["value"]
            break
    return {
        "accession": entry.get("primaryAccession"),
        "name": name,
        "organism": (entry.get("organism") or {}).get("scientificName"),
        "reviewed": is_reviewed(entry),
        "how": "exact sequence match",
        "identity": 100.0,
        "coverage": 100.0,
    }


def blast_match(sequence: str) -> dict | None:
    """The best Swiss-Prot hit for this sequence, with how well it matches.

    Everything found is cached; how close a hit has to be before the target is
    named after it is decided in :func:`main`, so the thresholds can be changed
    without searching again.
    """
    data = urllib.parse.urlencode(
        {
            "email": BLAST_EMAIL,
            "program": "blastp",
            "stype": "protein",
            "database": "uniprotkb_swissprot",
            "matrix": "BLOSUM62",
            "exp": "1e-10",
            "alignments": "5",
            "scores": "5",
            "sequence": sequence,
        }
    ).encode()
    request = urllib.request.Request(
        f"{BLAST}/run", data=data, headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            job = response.read().decode("utf-8").strip()
    except (urllib.error.URLError, OSError, TimeoutError):
        return None
    for _ in range(POLL_LIMIT):
        status = (get(f"{BLAST}/status/{job}") or "").strip()
        if status == "FINISHED":
            break
        if status in {"ERROR", "FAILURE", "NOT_FOUND"}:
            return None
        time.sleep(POLL_SECONDS)
    else:
        return None
    body = get(f"{BLAST}/result/{job}/json", timeout=120)
    if not body:
        return None
    try:
        hits = json.loads(body).get("hits") or []
    except json.JSONDecodeError:
        return None
    if not hits:
        return None
    hit = hits[0]
    hsp = (hit.get("hit_hsps") or [{}])[0]
    identity = float(hsp.get("hsp_identity") or 0)
    covered = abs(int(hsp.get("hsp_query_to") or 0) - int(hsp.get("hsp_query_from") or 0)) + 1
    coverage = 100.0 * covered / max(1, len(sequence))
    return {
        "accession": hit.get("hit_acc"),
        "reviewed": True,
        "name": hit.get("hit_uni_de") or hit.get("hit_desc"),
        "organism": hit.get("hit_uni_os") or hit.get("hit_os"),
        "how": "BLAST against UniProtKB/Swiss-Prot",
        "identity": round(identity, 1),
        "coverage": round(coverage, 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DB_PATH)
    parser.add_argument("--offline", action="store_true", help="Use only the cache.")
    parser.add_argument("--min-identity", type=float, default=95.0)
    parser.add_argument("--min-coverage", type=float, default=80.0)
    parser.add_argument("--limit", type=int, default=0, help="Identify at most this many targets.")
    args = parser.parse_args()

    if not args.database.is_file():
        print(f"database not found: {args.database}", file=sys.stderr)
        return 1

    cache = {}
    if MATCH_CACHE.is_file():
        try:
            cache = json.loads(MATCH_CACHE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            cache = {}

    connection = sqlite3.connect(args.database)
    connection.row_factory = sqlite3.Row
    rows = [
        row
        for row in connection.execute(
            """
            SELECT chembl_id, name, uniprot_id, fasta
            FROM proteins
            WHERE fasta IS NOT NULL AND TRIM(fasta) != ''
            """
        )
    ]
    jobs = []
    for row in rows:
        sequence = clean(row["fasta"])
        if not sequence:
            continue
        checksum = crc64(sequence)
        accession = (row["uniprot_id"] or "").strip()
        # Targets with no accession of their own, and the ones this script gave
        # an accession to, which a better match can still improve.
        if accession and (cache.get(checksum) or {}).get("accession") != accession:
            continue
        jobs.append((row["chembl_id"], sequence, checksum))
    pending = [
        job
        for job in jobs
        if job[2] not in cache
        or not (cache[job[2]].get("reviewed") or cache[job[2]].get("blasted"))
    ]
    if args.limit:
        pending = pending[: args.limit]
    print(f"{len(jobs)} targets to identify from their sequence; {len(pending)} need a lookup", flush=True)

    if pending and not args.offline:
        def identify(job):
            _, sequence, checksum = job
            match = exact_match(checksum)
            if match and match.get("reviewed"):
                return checksum, match
            # An unreviewed entry carries the sequence but often only a stub of
            # a name ("Tyrosine-protein kinase"), so a Swiss-Prot hit that is
            # close enough is the better name for the same protein.
            hit = blast_match(sequence)
            if hit and hit.get("identity", 0) >= args.min_identity and hit.get("coverage", 0) >= args.min_coverage:
                return checksum, {**hit, "blasted": True}
            # "blasted" records that the search has been run, so a rerun does not
            # repeat it for a sequence Swiss-Prot has nothing close to.
            return checksum, {**(match or hit or {"accession": None}), "blasted": True}

        done = 0
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for checksum, match in pool.map(identify, pending):
                cache[checksum] = match
                done += 1
                if done % 10 == 0 or done == len(pending):
                    found = sum(1 for value in cache.values() if value.get("accession"))
                    print(f"  identified {done}/{len(pending)} ({found} matched so far)", flush=True)
                    MATCH_CACHE.write_text(
                        json.dumps(cache, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
                        encoding="utf-8",
                    )
        MATCH_CACHE.write_text(
            json.dumps(cache, indent=1, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    named = too_far = 0
    for identifier, _sequence, checksum in jobs:
        match = cache.get(checksum) or {}
        if not match.get("accession") or not match.get("name"):
            continue
        if match.get("identity", 0) < args.min_identity or match.get("coverage", 0) < args.min_coverage:
            # A distant homologue, usually the same enzyme in another species.
            # Naming the target after it would be a guess, so it keeps its
            # source identifier.
            too_far += 1
            continue
        connection.execute(
            "UPDATE proteins SET uniprot_id = ?, name = ?, organism = COALESCE(organism, ?) WHERE chembl_id = ?",
            (match["accession"], match["name"], match.get("organism"), identifier),
        )
        named += 1
    connection.commit()
    unnamed = connection.execute(
        "SELECT COUNT(*) FROM proteins WHERE name LIKE 'Unnamed%' OR name = chembl_id"
    ).fetchone()[0]
    connection.close()
    print(
        f"named {named} targets from their sequence; {too_far} had only a distant "
        f"homologue and {unnamed} targets are still unidentified",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
