import json
import sqlite3
import zlib
import uvicorn
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from app.config import settings
from app.services.chemistry import is_valid_smiles
try:
    import torch
    from torch import nn
    from torch.nn.utils.rnn import pack_padded_sequence
    TORCH_AVAILABLE = True
except ImportError:
    torch = None
    nn = None
    TORCH_AVAILABLE = False

try:
    from rdkit import Chem
    from rdkit.Chem import Descriptors, Lipinski, rdMolDescriptors
    RDKIT_AVAILABLE = True
except ImportError:
    Chem = None
    Descriptors = None
    Lipinski = None
    rdMolDescriptors = None
    RDKIT_AVAILABLE = False


DB_PATH = Path(__file__).resolve().parent / "data" / "dti.db"
MODEL_PATH = Path(__file__).resolve().parent / "models" / "dti_deep_model.pt"
METRICS_PATH = Path(__file__).resolve().parent / "models" / "dti_metrics.json"
ML_MODEL_PATH = Path(__file__).resolve().parent / "models" / "dti_ml_baseline.pt"
ML_METRICS_PATH = Path(__file__).resolve().parent / "models" / "dti_benchmark_metrics.json"
TOX21_MODEL_PATH = Path(__file__).resolve().parent / "models" / "tox21_model.pt"
TOX21_METRICS_PATH = Path(__file__).resolve().parent / "models" / "tox21_metrics.json"
_DL_MODEL = None
_DL_VOCABULARIES = None
_DL_METRICS = None
_ML_MODEL = None
_ML_CALIBRATOR = None
_ML_CHECKPOINT = None
_TOX21_MODEL = None
_TOX21_CHECKPOINT = None


if TORCH_AVAILABLE:
    class Tox21Model(nn.Module):
        def __init__(self, feature_count, task_count):
            super().__init__()
            self.layers = nn.Sequential(
                nn.Linear(feature_count, 512),
                nn.ReLU(),
                nn.Dropout(0.25),
                nn.Linear(512, task_count),
            )

        def forward(self, features):
            return self.layers(features)


    class LogisticBaseline(nn.Module):
        def __init__(self, feature_count):
            super().__init__()
            self.linear = nn.Linear(feature_count, 1)

        def forward(self, features):
            return self.linear(features).squeeze(1)


    class DtiDeepModel(nn.Module):
        def __init__(self, smiles_vocab_size, protein_vocab_size, embedding_size=64, hidden_size=128):
            super().__init__()
            self.smiles_embedding = nn.Embedding(smiles_vocab_size, embedding_size, padding_idx=0)
            self.smiles_gru = nn.GRU(embedding_size, hidden_size, batch_first=True)
            self.protein_embedding = nn.Embedding(protein_vocab_size, embedding_size, padding_idx=0)
            self.protein_gru = nn.GRU(embedding_size, hidden_size, batch_first=True)
            self.classifier = nn.Sequential(
                nn.Linear(hidden_size * 2, 128),
                nn.ReLU(),
                nn.Dropout(0.25),
                nn.Linear(128, 1),
            )

        def forward(self, smiles, protein):
            smiles_lengths = smiles.ne(0).sum(dim=1).clamp(min=1).cpu()
            protein_lengths = protein.ne(0).sum(dim=1).clamp(min=1).cpu()
            smiles_packed = pack_padded_sequence(
                self.smiles_embedding(smiles),
                smiles_lengths,
                batch_first=True,
                enforce_sorted=False,
            )
            protein_packed = pack_padded_sequence(
                self.protein_embedding(protein),
                protein_lengths,
                batch_first=True,
                enforce_sorted=False,
            )
            _, smiles_hidden = self.smiles_gru(smiles_packed)
            _, protein_hidden = self.protein_gru(protein_packed)
            features = torch.cat((smiles_hidden[-1], protein_hidden[-1]), dim=1)
            return self.classifier(features).squeeze(1)
else:
    DtiDeepModel = None


def db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def rows(query, params=()):
    with db() as connection:
        return [dict(row) for row in connection.execute(query, params).fetchall()]


def integer_param(params, name, default, minimum, maximum):
    try:
        value = int(params.get(name, [default])[0])
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, value))


def stats_response():
    with db() as connection:
        result = {
            "proteins": connection.execute("SELECT COUNT(*) FROM proteins").fetchone()[0],
            "compounds": connection.execute("SELECT COUNT(*) FROM compounds").fetchone()[0],
            "activities": connection.execute("SELECT COUNT(*) FROM activities").fetchone()[0],
            "activities_with_pchembl": connection.execute(
                "SELECT COUNT(*) FROM activities WHERE pchembl_value IS NOT NULL"
            ).fetchone()[0],
            "assay_types": [
                row[0] for row in connection.execute(
                    "SELECT DISTINCT assay_type FROM activities WHERE assay_type IS NOT NULL ORDER BY assay_type"
                )
            ],
            "standard_types": [
                row[0] for row in connection.execute(
                    "SELECT DISTINCT standard_type FROM activities WHERE standard_type IS NOT NULL ORDER BY standard_type"
                )
            ],
        }
    return result


def evidence_response():
    with db() as connection:
        proteins = connection.execute("SELECT COUNT(*) FROM proteins").fetchone()[0]
        compounds = connection.execute("SELECT COUNT(*) FROM compounds").fetchone()[0]
        activities = connection.execute("SELECT COUNT(*) FROM activities").fetchone()[0]
        pchembl = connection.execute(
            "SELECT COUNT(*) FROM activities WHERE pchembl_value IS NOT NULL"
        ).fetchone()[0]
        missing_smiles = connection.execute(
            "SELECT COUNT(*) FROM compounds WHERE smiles IS NULL OR smiles = ''"
        ).fetchone()[0]
        missing_fasta = connection.execute(
            "SELECT COUNT(*) FROM proteins WHERE fasta IS NULL OR fasta = ''"
        ).fetchone()[0]
        year_range = connection.execute(
            "SELECT MIN(document_year), MAX(document_year) FROM activities "
            "WHERE document_year IS NOT NULL"
        ).fetchone()
        assay_types = connection.execute(
            "SELECT COALESCE(standard_type, 'Unknown') AS type, COUNT(*) AS count "
            "FROM activities GROUP BY COALESCE(standard_type, 'Unknown') "
            "ORDER BY count DESC LIMIT 12"
        ).fetchall()
        organism_coverage = connection.execute(
            "SELECT COUNT(DISTINCT organism) FROM proteins WHERE organism IS NOT NULL"
        ).fetchone()[0]

    return {
        "dataset": {
            "proteins": proteins,
            "compounds": compounds,
            "activities": activities,
            "activities_with_pchembl": pchembl,
            "pchembl_coverage": round(pchembl / activities, 4) if activities else 0,
            "missing_smiles": missing_smiles,
            "missing_fasta": missing_fasta,
            "year_range": [year_range[0], year_range[1]] if year_range and year_range[0] else None,
            "organism_coverage": organism_coverage,
            "assay_types": [{"type": row["type"], "count": row["count"]} for row in assay_types],
        },
        "model_card": dl_status_response(),
        "limitations": [
            "pChEMBL values are retrospective experimental measurements, not prospective binding predictions.",
            "Unrecorded compound-target pairs are provisional negatives and are not confirmed inactive.",
            "Cold-protein and cold-compartment generalization are not established prospectively.",
            "RDKit descriptors and molecular fingerprints are unavailable while its native DLL is blocked.",
            "No molecular docking executable or validated docking pipeline is configured.",
        ],
    }


def batch_predict_response(payload):
    entries = payload.get("compounds", [])
    if not isinstance(entries, list) or not entries:
        raise ValueError("A non-empty compounds list is required.")
    if len(entries) > 100:
        raise ValueError("Batch screening is limited to 100 compounds.")

    protein_value = str(payload.get("protein", "")).strip()
    top_n = max(1, min(100, int(payload.get("top_n", 20))))
    protein = None
    with db() as connection:
        if protein_value:
            protein = connection.execute(
                "SELECT * FROM proteins WHERE chembl_id = ? OR pdb_id = ?",
                (protein_value.upper(), protein_value.upper()),
            ).fetchone()

        results = []
        unresolved = []
        for raw in entries[:top_n]:
            token = str(raw).strip()
            if not token:
                continue
            row = connection.execute(
                "SELECT c.id, c.chembl_id, c.name, c.smiles, "
                "MAX(a.pchembl_value) AS affinity "
                "FROM compounds c LEFT JOIN activities a ON a.compound_id = c.id "
                "WHERE c.chembl_id = ? OR c.name = ? OR c.smiles = ? "
                "GROUP BY c.id LIMIT 1",
                (token.upper(), token, token),
            ).fetchone()
            if row:
                protein_affinity = None
                if protein:
                    activity = connection.execute(
                        "SELECT MAX(pchembl_value) FROM activities "
                        "WHERE compound_id = ? AND protein_id = ?",
                        (row["id"], protein["id"]),
                    ).fetchone()[0]
                    protein_affinity = activity
                results.append({
                    "name": row["name"] or "Unknown",
                    "chembl_id": row["chembl_id"],
                    "smiles": row["smiles"] or "",
                    "predicted_affinity": protein_affinity if protein_affinity is not None else row["affinity"] or 0,
                    "protein_affinity": protein_affinity,
                    "vina_score": None,
                    "pdb": protein["pdb_id"] if protein else "1M17",
                    "evidence_type": "ChEMBL activity lookup",
                })
            else:
                unresolved.append(token)

    return {
        "results": results,
        "unresolved": unresolved,
        "count": len(results),
        "model": dl_status_response(),
        "caveat": "Batch results use exact ChEMBL identifiers/names/SMILES or target-specific activity maxima; they are not docking or prospective predictions.",
    }


def proteins_response(params):
    q = params.get("q", [""])[0].strip()
    limit = integer_param(params, "limit", 25, 1, 100)
    offset = integer_param(params, "offset", 0, 0, 10_000_000)
    where = ""
    arguments = []
    if q:
        like = f"%{q}%"
        where = """WHERE chembl_id LIKE ? OR name LIKE ? OR pdb_id LIKE ? OR uniprot_id LIKE ?"""
        arguments = [like, like, like, like]

    with db() as connection:
        total = connection.execute(
            f"SELECT COUNT(*) FROM proteins {where}", arguments
        ).fetchone()[0]
        items = [
            {
                "chembl_id": row["chembl_id"],
                "name": row["name"],
                "organism": row["organism"],
                "target_type": row["target_type"],
                "uniprot_id": row["uniprot_id"],
                "pdb_id": row["pdb_id"],
                "fasta": row["fasta"],
                "activity_count": row["activity_count"],
            }
            for row in connection.execute(
                f"""
                SELECT p.*, COALESCE(a.activity_count, 0) AS activity_count
                FROM proteins p
                LEFT JOIN (
                    SELECT protein_id, COUNT(*) AS activity_count
                    FROM activities GROUP BY protein_id
                ) a ON a.protein_id = p.id
                {where}
                ORDER BY activity_count DESC, p.name
                LIMIT ? OFFSET ?
                """,
                arguments + [limit, offset],
            )
        ]
    return {"total": total, "limit": limit, "offset": offset, "items": items}


def compounds_response(params):
    q = params.get("q", [""])[0].strip()
    limit = integer_param(params, "limit", 25, 1, 100)
    offset = integer_param(params, "offset", 0, 0, 10_000_000)
    where = ""
    arguments = []
    if q:
        like = f"%{q}%"
        where = "WHERE chembl_id LIKE ? OR name LIKE ? OR smiles LIKE ?"
        arguments = [like, like, like]

    with db() as connection:
        total = connection.execute(
            f"SELECT COUNT(*) FROM compounds {where}", arguments
        ).fetchone()[0]
        items = [
            {
                "chembl_id": row["chembl_id"],
                "name": row["name"],
                "smiles": row["smiles"],
                "molecular_weight": row["molecular_weight"],
                "alogp": row["alogp"],
                "max_phase": row["max_phase"],
                "ro5_violations": row["ro5_violations"],
                "activity_count": row["activity_count"],
            }
            for row in connection.execute(
                f"""
                SELECT c.*, COALESCE(a.activity_count, 0) AS activity_count
                FROM compounds c
                LEFT JOIN (
                    SELECT compound_id, COUNT(*) AS activity_count
                    FROM activities GROUP BY compound_id
                ) a ON a.compound_id = c.id
                {where}
                ORDER BY activity_count DESC, c.chembl_id
                LIMIT ? OFFSET ?
                """,
                arguments + [limit, offset],
            )
        ]
    return {"total": total, "limit": limit, "offset": offset, "items": items}


def activities_response(params):
    limit = integer_param(params, "limit", 25, 1, 100)
    offset = integer_param(params, "offset", 0, 0, 10_000_000)
    clauses = []
    arguments = []

    filters = (
        ("protein", "p.chembl_id = ?", lambda value: value.upper()),
        ("compound", "c.chembl_id = ?", lambda value: value.upper()),
        ("standard_type", "a.standard_type = ?", lambda value: value),
    )
    for name, clause, transform in filters:
        value = params.get(name, [""])[0].strip()
        if value:
            clauses.append(clause)
            arguments.append(transform(value))

    value = params.get("min_pchembl", [""])[0].strip()
    if value:
        try:
            clauses.append("a.pchembl_value >= ?")
            arguments.append(float(value))
        except ValueError:
            pass

    q = params.get("q", [""])[0].strip()
    if q:
        like = f"%{q}%"
        clauses.append("(c.name LIKE ? OR c.chembl_id LIKE ? OR p.name LIKE ? OR a.assay_chembl_id LIKE ?)")
        arguments.extend([like, like, like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    join = "JOIN compounds c ON c.id = a.compound_id JOIN proteins p ON p.id = a.protein_id"
    with db() as connection:
        total = connection.execute(
            f"SELECT COUNT(*) FROM activities a {join} {where}", arguments
        ).fetchone()[0]
        item_rows = connection.execute(
            f"""
            SELECT a.*, c.chembl_id AS compound_chembl_id, c.name AS compound_name,
                   c.smiles, p.chembl_id AS protein_chembl_id, p.name AS protein_name,
                   p.pdb_id
            FROM activities a {join} {where}
            ORDER BY a.pchembl_value DESC NULLS LAST, a.id
            LIMIT ? OFFSET ?
            """,
            arguments + [limit, offset],
        ).fetchall()

    items = [
        {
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
        for row in item_rows
    ]
    return {"total": total, "limit": limit, "offset": offset, "items": items}


def protein_detail(chembl_id):
    with db() as connection:
        protein = connection.execute(
            "SELECT * FROM proteins WHERE chembl_id = ?", (chembl_id.upper(),)
        ).fetchone()
        if protein is None:
            return None
        count = connection.execute(
            "SELECT COUNT(*) FROM activities WHERE protein_id = ?", (protein["id"],)
        ).fetchone()[0]
    return {
        "chembl_id": protein["chembl_id"], "name": protein["name"],
        "organism": protein["organism"], "target_type": protein["target_type"],
        "uniprot_id": protein["uniprot_id"], "pdb_id": protein["pdb_id"],
        "fasta": protein["fasta"], "activity_count": count,
    }


def molecular_descriptors(smiles):
    if not RDKIT_AVAILABLE or not smiles:
        return {
            "lipinski": None,
            "tpsa": None,
            "hbd": None,
            "hba": None,
            "rotatable_bonds": None,
            "logp": None,
        }
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        return {
            "lipinski": None,
            "tpsa": None,
            "hbd": None,
            "hba": None,
            "rotatable_bonds": None,
            "logp": None,
        }
    molecular_weight = Descriptors.MolWt(molecule)
    logp = Descriptors.MolLogP(molecule)
    hbd = Lipinski.NumHDonors(molecule)
    hba = Lipinski.NumHAcceptors(molecule)
    rotatable_bonds = Lipinski.NumRotatableBonds(molecule)
    violations = sum((
        molecular_weight >= 500,
        logp >= 5,
        hbd >= 5,
        hba >= 10,
    ))
    return {
        "lipinski": {
            "passes": violations == 0,
            "violations": violations,
            "molecular_weight": round(molecular_weight, 2),
            "logp": round(logp, 2),
            "hbd": hbd,
            "hba": hba,
            "rotatable_bonds": rotatable_bonds,
        },
        "tpsa": round(rdMolDescriptors.CalcTPSA(molecule), 2),
        "hbd": hbd,
        "hba": hba,
        "rotatable_bonds": rotatable_bonds,
        "logp": round(logp, 2),
    }


def compound_detail(chembl_id):
    with db() as connection:
        compound = connection.execute(
            "SELECT * FROM compounds WHERE chembl_id = ?", (chembl_id.upper(),)
        ).fetchone()
        if compound is None:
            return None
        count = connection.execute(
            "SELECT COUNT(*) FROM activities WHERE compound_id = ?", (compound["id"],)
        ).fetchone()[0]
    descriptors = molecular_descriptors(compound["smiles"])
    if descriptors["lipinski"] is None and compound["ro5_violations"] is not None:
        descriptors["lipinski"] = {
            "passes": compound["ro5_violations"] == 0,
            "violations": compound["ro5_violations"],
            "molecular_weight": compound["molecular_weight"],
            "logp": compound["alogp"],
            "hbd": None,
            "hba": None,
            "rotatable_bonds": None,
            "source": "ChEMBL stored properties",
        }
    return {
        "chembl_id": compound["chembl_id"], "name": compound["name"],
        "smiles": compound["smiles"], "molecular_weight": compound["molecular_weight"],
        "alogp": compound["alogp"], "max_phase": compound["max_phase"],
        "ro5_violations": compound["ro5_violations"], "activity_count": count,
        **descriptors,
    }


def top_ligands(chembl_id, limit):
    with db() as connection:
        protein = connection.execute(
            "SELECT * FROM proteins WHERE chembl_id = ?", (chembl_id.upper(),)
        ).fetchone()
        if protein is None:
            return None
        rows_found = connection.execute(
            """
            SELECT c.chembl_id, c.name, c.smiles, MAX(a.pchembl_value) AS pchembl_value,
                   a.standard_type, a.standard_value, a.standard_units, a.assay_chembl_id
            FROM activities a
            JOIN compounds c ON c.id = a.compound_id
            WHERE a.protein_id = ? AND a.pchembl_value IS NOT NULL
            GROUP BY c.id
            ORDER BY pchembl_value DESC
            LIMIT ?
            """,
            (protein["id"], limit),
        ).fetchall()
    return [
        {
            "chembl_id": row["chembl_id"], "name": row["name"], "smiles": row["smiles"],
            "pchembl_value": row["pchembl_value"], "standard_type": row["standard_type"],
            "standard_value": row["standard_value"], "standard_units": row["standard_units"],
            "assay_chembl_id": row["assay_chembl_id"], "pdb": protein["pdb_id"],
        }
        for row in rows_found
    ]


def load_dl_model():
    global _DL_MODEL, _DL_VOCABULARIES, _DL_METRICS
    if not TORCH_AVAILABLE:
        return None
    if _DL_MODEL is not None:
        return _DL_MODEL
    if not MODEL_PATH.exists():
        return None

    if METRICS_PATH.exists():
        metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
        _DL_METRICS = metrics
        cold_auc = metrics.get("metrics", {}).get("roc_auc")
        if metrics.get("split") == "cold-protein holdout" and cold_auc is not None and cold_auc <= 0.5:
            return None

    checkpoint = torch.load(MODEL_PATH, map_location="cpu", weights_only=False)
    if checkpoint.get("sequence_handling") != "packed":
        return None
    smiles_vocabulary = checkpoint["smiles_vocabulary"]
    protein_vocabulary = checkpoint["protein_vocabulary"]
    model = DtiDeepModel(
        len(smiles_vocabulary) + 2,
        len(protein_vocabulary) + 2,
        checkpoint["embedding_size"],
        checkpoint["hidden_size"],
    )
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    _DL_MODEL = model
    _DL_VOCABULARIES = {
        "smiles": smiles_vocabulary,
        "protein": protein_vocabulary,
        "smiles_length": checkpoint["smiles_length"],
        "protein_length": checkpoint["protein_length"],
    }
    return model


def load_ml_baseline():
    global _ML_MODEL, _ML_CALIBRATOR, _ML_CHECKPOINT
    if not TORCH_AVAILABLE or not ML_MODEL_PATH.exists():
        return None
    if _ML_MODEL is not None:
        return _ML_MODEL
    checkpoint = torch.load(ML_MODEL_PATH, map_location="cpu", weights_only=False)
    model = LogisticBaseline(checkpoint["feature_count"])
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    calibrator = nn.Linear(1, 1)
    calibrator.load_state_dict(checkpoint["calibrator_state"])
    calibrator.eval()
    _ML_MODEL = model
    _ML_CALIBRATOR = calibrator
    _ML_CHECKPOINT = checkpoint
    return model


def load_tox21_model():
    global _TOX21_MODEL, _TOX21_CHECKPOINT
    if not TORCH_AVAILABLE or not TOX21_MODEL_PATH.exists():
        return None
    if _TOX21_MODEL is not None:
        return _TOX21_MODEL
    if not TOX21_METRICS_PATH.exists():
        return None
    metrics = json.loads(TOX21_METRICS_PATH.read_text(encoding="utf-8"))
    if (metrics.get("macro_roc_auc") or 0) <= 0.5:
        return None
    checkpoint = torch.load(TOX21_MODEL_PATH, map_location="cpu", weights_only=False)
    model = Tox21Model(checkpoint["feature_count"], len(checkpoint["tasks"]))
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    _TOX21_MODEL = model
    _TOX21_CHECKPOINT = checkpoint
    return model


def tox21_features(smiles):
    if _TOX21_CHECKPOINT is None:
        raise RuntimeError("Tox21 model must be loaded before feature generation.")
    feature_count = _TOX21_CHECKPOINT["feature_count"]
    vector = array("f", [0.0]) * feature_count
    for size in (2, 3, 4):
        for index in range(max(0, len(smiles) - size + 1)):
            gram = ("s:" + smiles[index:index + size]).encode("utf-8")
            vector[zlib.crc32(gram) % feature_count] += 1.0
    return torch.tensor(vector)


def ml_pair_features(smiles, fasta):
    feature_count = _ML_CHECKPOINT["feature_count"]
    vector = array("f", [0.0]) * feature_count
    max_length = _ML_CHECKPOINT["max_sequence_length"]
    for namespace, sequence in (
        ("s", str(smiles or "")),
        ("p", "".join(str(fasta or "").split()).upper()[:max_length]),
    ):
        prefix = namespace.encode("ascii") + b":"
        for size in (3, 4):
            for index in range(max(0, len(sequence) - size + 1)):
                feature = prefix + sequence[index:index + size].encode("utf-8")
                vector[zlib.crc32(feature) % feature_count] += 1.0
    return torch.tensor(vector)


def encode_sequence(value, vocabulary, length):
    encoded = [vocabulary.get(char, 1) for char in str(value or "")[:length]]
    if len(encoded) < length:
        encoded.extend([0] * (length - len(encoded)))
    return encoded


def protein_sequence(value):
    return "".join(
        char
        for line in str(value or "").splitlines()
        if line.strip() and not line.lstrip().startswith(">")
        for char in line.upper()
        if char.isalpha()
    )


def dl_status_response():
    if not TORCH_AVAILABLE:
        dl_available = False
        dl_type = "pChEMBL ranking fallback"
        dl_reason = "PyTorch is not installed"
    else:
        model = load_dl_model()
        dl_available = model is not None
        dl_type = "Dual-GRU DTI classifier" if dl_available else "pChEMBL ranking fallback"
        dl_reason = (
            None
            if dl_available
            else "Trained model is missing, incompatible, or did not exceed chance on cold-protein validation."
        )

    baseline = load_ml_baseline() if TORCH_AVAILABLE else None
    benchmark_metrics = (
        json.loads(ML_METRICS_PATH.read_text(encoding="utf-8"))
        if ML_METRICS_PATH.exists()
        else None
    )
    benchmark_auc = (
        benchmark_metrics.get("metrics", {}).get("roc_auc")
        if benchmark_metrics
        else None
    )
    baseline_ready = baseline is not None and benchmark_auc is not None and benchmark_auc > 0.5
    tox21_model = (
        load_tox21_model()
        if settings.ENABLE_TOX21 and TORCH_AVAILABLE
        else None
    )
    tox21_metrics = (
        json.loads(TOX21_METRICS_PATH.read_text(encoding="utf-8"))
        if settings.ENABLE_TOX21 and TOX21_METRICS_PATH.exists()
        else None
    )
    return {
        "available": dl_available,
        "type": dl_type,
        "reason": dl_reason,
        "metrics": _DL_METRICS,
        "metrics_caveat": (
            "Metrics use a cold-protein holdout, but labels include unrecorded pairs as provisional negatives; "
            "this is not prospective or clinical validation."
            if _DL_METRICS and _DL_METRICS.get("split") == "cold-protein holdout"
            else "Existing DL metrics use a random pair split and may be optimistic; "
            "they do not establish cold-protein generalization."
            if _DL_METRICS
            else None
        ),
        "ml_baseline": {
            "available": baseline is not None,
            "type": "Hashed character n-gram logistic regression" if baseline is not None else None,
            "metrics": benchmark_metrics,
            "deployment_ready": baseline_ready,
            "reason": (
                "Cold-protein ROC-AUC did not exceed chance; baseline is not used for live ranking."
                if baseline is not None and not baseline_ready
                else None
            ),
        },
        "chemistry_tools": {
            "rdkit_available": RDKIT_AVAILABLE,
            "reason": None if RDKIT_AVAILABLE else "RDKit could not load its native extension in this Python environment",
        },
        "docking": {"available": False, "reason": "No molecular docking executable is configured"},
        "admet": {
            "enabled": settings.ENABLE_TOX21,
            "available": tox21_model is not None,
            "type": "Tox21 assay classifier" if tox21_model is not None else None,
            "metrics": tox21_metrics,
            "reason": None if tox21_model is not None else "Tox21 model is missing or did not exceed chance on its random holdout",
            "scope": "12 specific in-vitro assay endpoints; not a complete ADMET profile",
        },
    }


def tox21_response(smiles):
    if not settings.ENABLE_TOX21:
        raise ValueError("This feature is not enabled.")
    if not isinstance(smiles, str) or not smiles.strip():
        raise ValueError("A non-empty SMILES string is required.")
    smiles = smiles.strip()
    if len(smiles) > 4096:
        raise ValueError("SMILES input must be 4096 characters or fewer.")
    valid_smiles = is_valid_smiles(smiles)
    if valid_smiles is None:
        raise RuntimeError("RDKit is required to validate Tox21 SMILES input.")
    if not valid_smiles:
        raise ValueError("Invalid SMILES string.")
    model = load_tox21_model()
    if model is None:
        return {
            "available": False,
            "detail": "Tox21 model is missing or did not pass the random-holdout discrimination gate.",
        }
    with torch.no_grad():
        scores = torch.sigmoid(model(tox21_features(smiles))).tolist()
    return {
        "available": True,
        "model": "Tox21 multi-task SMILES character n-gram neural classifier",
        "source": "DeepChem public Tox21 dataset",
        "source_url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/tox21.csv.gz",
        "interpretation": "Uncalibrated assay activity scores; not a complete ADMET profile or clinical toxicity determination.",
        "predictions": [
            {"assay": task, "assay_activity_score": float(score)}
            for task, score in zip(_TOX21_CHECKPOINT["tasks"], scores)
        ],
        "metrics": json.loads(TOX21_METRICS_PATH.read_text(encoding="utf-8"))
        if TOX21_METRICS_PATH.exists()
        else None,
    }


def predict_response(payload):
    input_type = str(payload.get("input_type", "")).lower()
    value = str(payload.get("value", "")).strip()
    top_n = max(1, min(100, int(payload.get("top_n", 20))))
    protein_id = None
    pdb = "1M17"
    protein_fasta = None

    with db() as connection:
        if input_type == "pdb" and value:
            protein = connection.execute(
                "SELECT * FROM proteins WHERE pdb_id = ?", (value.upper(),)
            ).fetchone()
            if not protein and value.upper() == "1M17":
                protein = connection.execute(
                    "SELECT * FROM proteins WHERE chembl_id = 'CHEMBL203'"
                ).fetchone()
            if protein:
                protein_id = protein["id"]
                pdb = protein["pdb_id"] or pdb
                protein_fasta = protein["fasta"]
        elif input_type == "fasta" and value:
            sequence = protein_sequence(value)
            proteins = connection.execute(
                "SELECT * FROM proteins WHERE fasta IS NOT NULL"
            ).fetchall()
            protein = None
            if sequence:
                for candidate in proteins:
                    candidate_sequence = protein_sequence(candidate["fasta"])
                    if sequence[:40] in candidate_sequence or candidate_sequence[:40] in sequence:
                        protein = candidate
                        break
            if protein:
                protein_id = protein["id"]
                pdb = protein["pdb_id"] or pdb
                protein_fasta = protein["fasta"]
        elif input_type == "protein" and value:
            protein = connection.execute(
                "SELECT * FROM proteins WHERE pdb_id = ? OR chembl_id = ?",
                (value.upper(), value.upper()),
            ).fetchone()
            if protein:
                protein_id = protein["id"]
                pdb = protein["pdb_id"] or pdb
                protein_fasta = protein["fasta"]

        if protein_id is None:
            protein_filter = ""
            arguments = [top_n]
        else:
            protein_filter = "AND a.protein_id = ?"
            arguments = [protein_id, top_n]

        query = f"""
            SELECT c.chembl_id, c.name, c.smiles,
                   MAX(a.pchembl_value) AS max_pchembl
            FROM activities a
            JOIN compounds c ON c.id = a.compound_id
            WHERE a.pchembl_value IS NOT NULL {protein_filter}
            GROUP BY c.id
            ORDER BY max_pchembl DESC
            LIMIT ?
        """
        ranked = connection.execute(query, arguments).fetchall()

    model = load_dl_model()
    dl_results = []
    ml_probabilities = {}
    if model is not None and protein_fasta:
        vocabularies = _DL_VOCABULARIES
        smiles_tensor = []
        protein_tensor = []
        valid_rows = []
        for row in ranked:
            if row["smiles"]:
                smiles_tensor.append(
                    encode_sequence(
                        row["smiles"],
                        vocabularies["smiles"],
                        vocabularies["smiles_length"],
                    )
                )
                protein_tensor.append(
                    encode_sequence(
                        protein_sequence(protein_fasta),
                        vocabularies["protein"],
                        vocabularies["protein_length"],
                    )
                )
                valid_rows.append(row)

        if valid_rows:
            smiles_tensor = torch.tensor(smiles_tensor, dtype=torch.long)
            protein_tensor = torch.tensor(protein_tensor, dtype=torch.long)
            with torch.no_grad():
                probabilities = torch.sigmoid(model(smiles_tensor, protein_tensor)).tolist()
            dl_results = [
                (row, float(probability))
                for row, probability in zip(valid_rows, probabilities)
            ]
            dl_results.sort(key=lambda item: item[1], reverse=True)

    model_status = dl_status_response()
    ml_model = load_ml_baseline() if model_status["ml_baseline"]["deployment_ready"] else None
    if ml_model is not None and protein_fasta:
        ml_rows = [row for row in ranked if row["smiles"]]
        if ml_rows:
            features = torch.stack([
                ml_pair_features(row["smiles"], protein_fasta)
                for row in ml_rows
            ])
            with torch.no_grad():
                logits = ml_model(features).unsqueeze(1)
                probabilities = torch.sigmoid(_ML_CALIBRATOR(logits)).squeeze(1).tolist()
            ml_probabilities = {
                row["chembl_id"]: float(probability)
                for row, probability in zip(ml_rows, probabilities)
            }

    return {
        "results": [
            {
                "name": row["name"] or "Unknown",
                "chembl_id": row["chembl_id"],
                "smiles": row["smiles"] or "",
                "predicted_affinity": row["max_pchembl"] or 0,
                "dl_probability": probability if dl_results else None,
                "ml_probability": ml_probabilities.get(row["chembl_id"]),
                "prediction_source": (
                    "Dual-GRU + logistic ML baseline + ChEMBL"
                    if dl_results and ml_probabilities
                    else "Dual-GRU deep learning + ChEMBL"
                    if dl_results
                    else "ChEMBL pChEMBL ranking"
                ),
                "vina_score": None,
                "pdb": pdb,
            }
            for row, probability in (
                dl_results if dl_results else [(row, None) for row in ranked]
            )
        ],
        "model": model_status,
    }


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_json(204, {})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path not in ("/api/predict", "/api/admet", "/api/batch-predict"):
            self.send_json(404, {"detail": "Not found"})
            return
        if parsed.path == "/api/admet" and not settings.ENABLE_TOX21:
            self.send_json(
                404,
                {"error": "feature_disabled", "detail": "This feature is not enabled."},
            )
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if parsed.path == "/api/admet" and length > 65536:
                self.send_json(413, {"detail": "Request body must be 64 KB or smaller."})
                return
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Request body must be a JSON object.")
            if parsed.path == "/api/admet":
                result = tox21_response(payload.get("smiles", ""))
                self.send_json(200 if result["available"] else 503, result)
                return
            if parsed.path == "/api/batch-predict":
                self.send_json(200, batch_predict_response(payload))
                return
            self.send_json(200, predict_response(payload))
        except (json.JSONDecodeError, ValueError, TypeError) as error:
            self.send_json(400, {"detail": str(error) or "Invalid JSON request"})

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        params = parse_qs(parsed.query)

        if path == "/health":
            self.send_json(200, {"status": "ok", "layer": "data", "version": "1.0.0"})
        elif path == "/api/features":
            self.send_json(200, {"ENABLE_TOX21": settings.ENABLE_TOX21})
        elif path == "/api/model/status":
            self.send_json(200, dl_status_response())
        elif path == "/api/evidence":
            self.send_json(200, evidence_response())
        elif path == "/api/stats":
            self.send_json(200, stats_response())
        elif path == "/api/proteins":
            self.send_json(200, proteins_response(params))
        elif path == "/api/compounds":
            self.send_json(200, compounds_response(params))
        elif path == "/api/activities":
            self.send_json(200, activities_response(params))
        elif path.startswith("/api/proteins/") and path.endswith("/top-ligands"):
            chembl_id = unquote(path.split("/")[-2])
            limit = integer_param(params, "limit", 20, 1, 100)
            result = top_ligands(chembl_id, limit)
            self.send_json(200 if result is not None else 404, result if result is not None else {"detail": "Protein not found"})
        elif path.startswith("/api/proteins/"):
            chembl_id = unquote(path.split("/")[-1])
            result = protein_detail(chembl_id)
            self.send_json(200 if result is not None else 404, result if result is not None else {"detail": "Protein not found"})
        elif path.startswith("/api/compounds/"):
            chembl_id = unquote(path.split("/")[-1])
            result = compound_detail(chembl_id)
            self.send_json(200 if result is not None else 404, result if result is not None else {"detail": "Compound not found"})
        else:
            self.send_json(404, {"detail": "Not found"})

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args))


if __name__ == "__main__":
    from app.config import settings

    uvicorn.run(
        "app.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
    )
