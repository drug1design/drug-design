try:
    from rdkit import Chem, DataStructs
    from rdkit.Chem import Descriptors, rdFingerprintGenerator, rdMolDescriptors
except (ImportError, OSError):
    Chem = None
    DataStructs = None
    Descriptors = None
    rdFingerprintGenerator = None
    rdMolDescriptors = None

RDKIT_AVAILABLE = all(
    item is not None
    for item in (Chem, DataStructs, Descriptors, rdFingerprintGenerator, rdMolDescriptors)
)


def is_valid_smiles(smiles: str) -> bool | None:
    if not RDKIT_AVAILABLE:
        return None
    return Chem.MolFromSmiles(smiles) is not None


def molecular_descriptors(smiles: str | None) -> dict:
    values = {
        "lipinski": None,
        "tpsa": None,
        "hbd": None,
        "hba": None,
        "rotatable_bonds": None,
        "logp": None,
    }
    if not smiles:
        return values | {
            "chemistry_status": {"available": False, "reason": "SMILES is not available."}
        }
    if not RDKIT_AVAILABLE:
        return values | {
            "chemistry_status": {
                "available": False,
                "reason": "RDKit is unavailable in this Python environment.",
            }
        }

    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        return values | {
            "chemistry_status": {
                "available": False,
                "reason": "The stored SMILES could not be parsed by RDKit.",
            }
        }

    molecular_weight = Descriptors.MolWt(molecule)
    logp = Descriptors.MolLogP(molecule)
    hbd = rdMolDescriptors.CalcNumHBD(molecule)
    hba = rdMolDescriptors.CalcNumHBA(molecule)
    rotatable_bonds = rdMolDescriptors.CalcNumRotatableBonds(molecule)
    violations = sum(
        (
            molecular_weight >= 500,
            logp >= 5,
            hbd >= 5,
            hba >= 10,
        )
    )
    return {
        "lipinski": {
            "passes": violations == 0,
            "violations": violations,
            "molecular_weight": round(molecular_weight, 2),
            "logp": round(logp, 2),
            "hbd": hbd,
            "hba": hba,
            "rotatable_bonds": rotatable_bonds,
            "source": "RDKit-calculated",
        },
        "tpsa": round(rdMolDescriptors.CalcTPSA(molecule), 2),
        "hbd": hbd,
        "hba": hba,
        "rotatable_bonds": rotatable_bonds,
        "logp": round(logp, 2),
        "chemistry_status": {"available": True, "reason": None},
    }


def rank_similar_compounds(target_smiles: str | None, candidates, limit: int) -> dict:
    method = "Morgan fingerprint Tanimoto"
    if not target_smiles:
        return {
            "method": method,
            "available": False,
            "reason": "Target compound has no SMILES.",
            "rdkit_available": RDKIT_AVAILABLE,
            "items": [],
        }
    if not RDKIT_AVAILABLE:
        return {
            "method": method,
            "available": False,
            "reason": "RDKit is unavailable in this Python environment.",
            "rdkit_available": False,
            "items": [],
        }

    target_molecule = Chem.MolFromSmiles(target_smiles)
    if target_molecule is None:
        return {
            "method": method,
            "available": False,
            "reason": "Target compound has an invalid SMILES.",
            "rdkit_available": True,
            "items": [],
        }

    generator = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048)
    target_fingerprint = generator.GetFingerprint(target_molecule)
    ranked = []
    skipped_invalid = 0
    for candidate in candidates:
        molecule = Chem.MolFromSmiles(candidate["smiles"])
        if molecule is None:
            skipped_invalid += 1
            continue
        fingerprint = generator.GetFingerprint(molecule)
        ranked.append(
            {
                "chembl_id": candidate["chembl_id"],
                "name": candidate["name"] or "Unknown",
                "smiles": candidate["smiles"],
                "similarity": round(
                    DataStructs.TanimotoSimilarity(target_fingerprint, fingerprint),
                    4,
                ),
            }
        )
    ranked.sort(key=lambda item: (-item["similarity"], item["chembl_id"]))
    return {
        "method": method,
        "available": True,
        "reason": None,
        "rdkit_available": True,
        "candidate_count": len(ranked),
        "skipped_invalid_candidates": skipped_invalid,
        "items": ranked[:limit],
    }
