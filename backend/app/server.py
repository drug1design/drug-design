from __future__ import annotations

import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from .db import DB_PATH, connect, init_db

HOST = "127.0.0.1"
PORT = 8000


def json_bytes(payload, status=200):
    body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    return status, body


def qget(qs, key, default=None):
    values = qs.get(key)
    if not values:
        return default
    return values[0]


def as_int(value, default, lo=None, hi=None):
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = default
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return n


def as_float(value):
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def compound_out(row, activity_count=0):
    return {
        "chembl_id": row["chembl_id"],
        "name": row["name"],
        "smiles": row["smiles"],
        "molecular_weight": row["molecular_weight"],
        "alogp": row["alogp"],
        "max_phase": row["max_phase"],
        "ro5_violations": row["ro5_violations"],
        "activity_count": activity_count,
    }


def protein_out(row, activity_count=0, include_fasta=False):
    return {
        "chembl_id": row["chembl_id"],
        "name": row["name"],
        "organism": row["organism"],
        "target_type": row["target_type"],
        "uniprot_id": row["uniprot_id"],
        "pdb_id": row["pdb_id"],
        "fasta": row["fasta"] if include_fasta else None,
        "activity_count": activity_count,
    }


def activity_out(row):
    return {
        "id": row["id"],
        "compound_chembl_id": row["compound_chembl_id"],
        "compound_name": row["compound_name"],
        "smiles": row["smiles"],
        "protein_chembl_id": row["protein_chembl_id"],
        "protein_name": row["protein_name"],
        "pdb_id": row["pdb_id"],
        "assay_chembl_id": row["assay_chembl_id"],
        "assay_description": row["assay_description"],
        "assay_type": row["assay_type"],
        "variant_mutation": row["variant_mutation"],
        "standard_type": row["standard_type"],
        "standard_relation": row["standard_relation"],
        "standard_value": row["standard_value"],
        "standard_units": row["standard_units"],
        "pchembl_value": row["pchembl_value"],
        "document_year": row["document_year"],
        "document_journal": row["document_journal"],
    }


def handle(path: str, qs: dict, method: str = "GET", body: bytes = None):
    if path == "/health":
        return json_bytes({"status": "ok", "layer": "data", "db": str(DB_PATH)})
    if path == "/api/stats":
        return stats()
    if path == "/api/compounds":
        return list_compounds(qs)
    if path.startswith("/api/compounds/"):
        return one_compound(unquote(path.split("/")[-1]))
    if path == "/api/proteins":
        return list_proteins(qs)
    if path.startswith("/api/proteins/") and path.endswith("/top-ligands"):
        chembl = unquote(path.split("/")[-2])
        return top_ligands(chembl, as_int(qget(qs, "limit"), 20, 1, 100))
    if path.startswith("/api/proteins/"):
        return one_protein(unquote(path.split("/")[-1]))
    if path == "/api/activities":
        return list_activities(qs)
    if path == "/api/predict" and method == "POST":
        return predict(qs, body)
    return json_bytes({"detail": "Not found"}, 404)


def stats():
    conn = connect()
    try:
        proteins = conn.execute("SELECT COUNT(*) FROM proteins").fetchone()[0]
        compounds = conn.execute("SELECT COUNT(*) FROM compounds").fetchone()[0]
        activities = conn.execute("SELECT COUNT(*) FROM activities").fetchone()[0]
        with_p = conn.execute(
            "SELECT COUNT(*) FROM activities WHERE pchembl_value IS NOT NULL"
        ).fetchone()[0]
        assay_types = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT assay_type FROM activities WHERE assay_type IS NOT NULL ORDER BY 1"
            )
        ]
        standard_types = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT standard_type FROM activities WHERE standard_type IS NOT NULL ORDER BY 1"
            )
        ]
    except sqlite3.OperationalError:
        return json_bytes({"detail": "قاعدة البيانات فارغة. شغّل سكربت الاستيراد."}, 503)
    finally:
        conn.close()
    return json_bytes(
        {
            "proteins": proteins,
            "compounds": compounds,
            "activities": activities,
            "activities_with_pchembl": with_p,
            "assay_types": assay_types,
            "standard_types": standard_types,
        }
    )


def list_compounds(qs):
    q = qget(qs, "q")
    limit = as_int(qget(qs, "limit"), 25, 1, 100)
    offset = as_int(qget(qs, "offset"), 0, 0)
    where = ""
    params: list = []
    if q:
        where = "WHERE c.chembl_id LIKE ? OR IFNULL(c.name,'') LIKE ? OR IFNULL(c.smiles,'') LIKE ?"
        like = f"%{q}%"
        params.extend([like, like, like])
    conn = connect()
    total = conn.execute(f"SELECT COUNT(*) FROM compounds c {where}", params).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT c.*, IFNULL(a.n, 0) AS activity_count
        FROM compounds c
        LEFT JOIN (SELECT compound_id, COUNT(*) n FROM activities GROUP BY compound_id) a
          ON a.compound_id = c.id
        {where}
        ORDER BY activity_count DESC, c.chembl_id
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()
    conn.close()
    return json_bytes(
        {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [compound_out(r, r["activity_count"]) for r in rows],
        }
    )


def one_compound(chembl_id: str):
    conn = connect()
    row = conn.execute(
        """
        SELECT c.*, IFNULL(a.n, 0) AS activity_count
        FROM compounds c
        LEFT JOIN (SELECT compound_id, COUNT(*) n FROM activities GROUP BY compound_id) a
          ON a.compound_id = c.id
        WHERE c.chembl_id = ?
        """,
        (chembl_id.upper(),),
    ).fetchone()
    conn.close()
    if not row:
        return json_bytes({"detail": "المركب غير موجود"}, 404)
    return json_bytes(compound_out(row, row["activity_count"]))


def list_proteins(qs):
    q = qget(qs, "q")
    limit = as_int(qget(qs, "limit"), 25, 1, 100)
    offset = as_int(qget(qs, "offset"), 0, 0)
    where = ""
    params: list = []
    if q:
        where = """WHERE p.chembl_id LIKE ? OR p.name LIKE ?
                   OR IFNULL(p.pdb_id,'') LIKE ? OR IFNULL(p.uniprot_id,'') LIKE ?"""
        like = f"%{q}%"
        params.extend([like, like, like, like])
    conn = connect()
    total = conn.execute(f"SELECT COUNT(*) FROM proteins p {where}", params).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT p.*, IFNULL(a.n, 0) AS activity_count
        FROM proteins p
        LEFT JOIN (SELECT protein_id, COUNT(*) n FROM activities GROUP BY protein_id) a
          ON a.protein_id = p.id
        {where}
        ORDER BY activity_count DESC, p.name
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()
    conn.close()
    return json_bytes(
        {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [protein_out(r, r["activity_count"]) for r in rows],
        }
    )


def one_protein(chembl_id: str):
    conn = connect()
    row = conn.execute(
        """
        SELECT p.*, IFNULL(a.n, 0) AS activity_count
        FROM proteins p
        LEFT JOIN (SELECT protein_id, COUNT(*) n FROM activities GROUP BY protein_id) a
          ON a.protein_id = p.id
        WHERE p.chembl_id = ?
        """,
        (chembl_id.upper(),),
    ).fetchone()
    conn.close()
    if not row:
        return json_bytes({"detail": "البروتين غير موجود"}, 404)
    return json_bytes(protein_out(row, row["activity_count"], include_fasta=True))


def top_ligands(chembl_id: str, limit: int):
    conn = connect()
    protein = conn.execute(
        "SELECT id, pdb_id FROM proteins WHERE chembl_id = ?", (chembl_id.upper(),)
    ).fetchone()
    if not protein:
        conn.close()
        return json_bytes({"detail": "البروتين غير موجود"}, 404)
    rows = conn.execute(
        """
        SELECT chembl_id, name, smiles, pchembl_value, standard_type, standard_value,
               standard_units, assay_chembl_id
        FROM (
          SELECT c.chembl_id, c.name, c.smiles, a.pchembl_value, a.standard_type,
                 a.standard_value, a.standard_units, a.assay_chembl_id,
                 ROW_NUMBER() OVER (PARTITION BY c.id ORDER BY a.pchembl_value DESC) AS rn
          FROM activities a
          JOIN compounds c ON c.id = a.compound_id
          WHERE a.protein_id = ? AND a.pchembl_value IS NOT NULL
        ) ranked
        WHERE rn = 1
        ORDER BY pchembl_value DESC
        LIMIT ?
        """,
        (protein["id"], limit),
    ).fetchall()
    conn.close()
    return json_bytes(
        [
            {
                "chembl_id": r["chembl_id"],
                "name": r["name"],
                "smiles": r["smiles"],
                "pchembl_value": r["pchembl_value"],
                "standard_type": r["standard_type"],
                "standard_value": r["standard_value"],
                "standard_units": r["standard_units"],
                "assay_chembl_id": r["assay_chembl_id"],
                "pdb": protein["pdb_id"],
            }
            for r in rows
        ]
    )


def list_activities(qs):
    q = qget(qs, "q")
    protein = qget(qs, "protein")
    compound = qget(qs, "compound")
    standard_type = qget(qs, "standard_type")
    min_pchembl = as_float(qget(qs, "min_pchembl"))
    limit = as_int(qget(qs, "limit"), 25, 1, 100)
    offset = as_int(qget(qs, "offset"), 0, 0)
    where = ["1=1"]
    params: list = []
    if protein:
        where.append("p.chembl_id = ?")
        params.append(protein.upper())
    if compound:
        where.append("c.chembl_id = ?")
        params.append(compound.upper())
    if standard_type:
        where.append("a.standard_type = ?")
        params.append(standard_type)
    if min_pchembl is not None:
        where.append("a.pchembl_value >= ?")
        params.append(min_pchembl)
    if q:
        where.append(
            "(IFNULL(c.name,'') LIKE ? OR c.chembl_id LIKE ? OR p.name LIKE ? OR IFNULL(a.assay_chembl_id,'') LIKE ?)"
        )
        like = f"%{q}%"
        params.extend([like, like, like, like])
    clause = " AND ".join(where)
    conn = connect()
    total = conn.execute(
        f"""
        SELECT COUNT(*) FROM activities a
        JOIN compounds c ON c.id = a.compound_id
        JOIN proteins p ON p.id = a.protein_id
        WHERE {clause}
        """,
        params,
    ).fetchone()[0]
    rows = conn.execute(
        f"""
        SELECT a.*, c.chembl_id AS compound_chembl_id, c.name AS compound_name, c.smiles,
               p.chembl_id AS protein_chembl_id, p.name AS protein_name, p.pdb_id
        FROM activities a
        JOIN compounds c ON c.id = a.compound_id
        JOIN proteins p ON p.id = a.protein_id
        WHERE {clause}
        ORDER BY (a.pchembl_value IS NULL), a.pchembl_value DESC, a.id
        LIMIT ? OFFSET ?
        """,
        [*params, limit, offset],
    ).fetchall()
    conn.close()
    return json_bytes(
        {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [activity_out(r) for r in rows],
        }
    )


def predict(qs, body):
    if not body:
        return json_bytes({"detail": "Missing request body"}, 400)
    try:
        data = json.loads(body.decode("utf-8"))
    except:
        return json_bytes({"detail": "Invalid JSON"}, 400)
    
    input_type = data.get("input_type")
    value = data.get("value")
    top_n = as_int(data.get("top_n"), 20, 1, 100)
    
    if not input_type or not value:
        return json_bytes({"detail": "Missing input_type or value"}, 400)
    
    conn = connect()
    protein = None
    if input_type == "pdb":
        protein = conn.execute(
            "SELECT id, pdb_id FROM proteins WHERE pdb_id = ?", (value.upper(),)
        ).fetchone()
    elif input_type == "fasta":
        protein = conn.execute(
            "SELECT id, pdb_id FROM proteins WHERE fasta IS NOT NULL LIMIT 1"
        ).fetchone()
    
    if not protein:
        # Return top compounds by overall pChEMBL
        rows = conn.execute(
            """
            SELECT c.chembl_id, c.name, c.smiles, MAX(a.pchembl_value) as max_pchembl
            FROM compounds c
            JOIN activities a ON c.id = a.compound_id
            WHERE a.pchembl_value IS NOT NULL
            GROUP BY c.id
            ORDER BY max_pchembl DESC
            LIMIT ?
            """,
            (top_n,),
        ).fetchall()
        conn.close()
        results = [
            {
                "name": row["name"] or "Unknown",
                "chembl_id": row["chembl_id"],
                "smiles": row["smiles"] or "",
                "predicted_affinity": row["max_pchembl"] or 0,
                "vina_score": None,
                "pdb": "1M17",
            }
            for row in rows
        ]
        return json_bytes({"results": results})
    
    rows = conn.execute(
        """
        SELECT c.chembl_id, c.name, c.smiles, MAX(a.pchembl_value) as max_pchembl
        FROM compounds c
        JOIN activities a ON c.id = a.compound_id
        WHERE a.protein_id = ? AND a.pchembl_value IS NOT NULL
        GROUP BY c.id
        ORDER BY max_pchembl DESC
        LIMIT ?
        """,
        (protein["id"], top_n),
    ).fetchall()
    conn.close()
    results = [
        {
            "name": row["name"] or "Unknown",
            "chembl_id": row["chembl_id"],
            "smiles": row["smiles"] or "",
            "predicted_affinity": row["max_pchembl"] or 0,
            "vina_score": None,
            "pdb": protein["pdb_id"] or "1M17",
        }
        for row in rows
    ]
    return json_bytes({"results": results})


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def _send(self, status, body, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Length", str(len(body)))
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(204, b"")

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        try:
            status, body = handle(parsed.path, qs, "GET")
        except sqlite3.OperationalError as exc:
            status, body = json_bytes({"detail": str(exc)}, 503)
        except Exception as exc:
            status, body = json_bytes({"detail": str(exc)}, 500)
        self._send(status, body)

    def do_POST(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length) if content_length > 0 else None
        try:
            status, body = handle(parsed.path, qs, "POST", body)
        except sqlite3.OperationalError as exc:
            status, body = json_bytes({"detail": str(exc)}, 503)
        except Exception as exc:
            status, body = json_bytes({"detail": str(exc)}, 500)
        self._send(status, body)


def main():
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"DTI data API on http://{HOST}:{PORT}  (db: {DB_PATH})")
    server.serve_forever()


if __name__ == "__main__":
    main()
