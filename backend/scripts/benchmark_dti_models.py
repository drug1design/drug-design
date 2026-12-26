"""RETIRED. Cold-protein benchmark for a hash-feature logistic-regression baseline.

Superseded by train_dti_classifier.py. This baseline scored ROC AUC 0.464 on
its own holdout, below chance, for the same reason as the Dual-GRU: random
unrecorded pairs are not confirmed inactive. Kept as a research record; its
checkpoint is no longer shipped. classification_metrics() below is still
imported by other scripts.

Unrecorded compound-protein pairs are provisional negatives, not confirmed
inactive interactions. This benchmark is exploratory, not clinical validation.
"""

from __future__ import annotations

import json
import math
import random
import sqlite3
import zlib
from array import array
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "dti.db"
MODEL_DIR = ROOT / "models"
MODEL_PATH = MODEL_DIR / "dti_ml_baseline.pt"
METRICS_PATH = MODEL_DIR / "dti_benchmark_metrics.json"
RANDOM_SEED = 42
FEATURE_COUNT = 2048
MAX_SEQUENCE_LENGTH = 512
EPOCHS = 12


def load_data():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    positive_rows = connection.execute(
        """
        SELECT c.id AS compound_id, c.smiles, p.id AS protein_id, p.fasta
        FROM activities a
        JOIN compounds c ON c.id = a.compound_id
        JOIN proteins p ON p.id = a.protein_id
        WHERE a.pchembl_value >= 6
          AND c.smiles IS NOT NULL AND c.smiles != ''
          AND p.fasta IS NOT NULL AND p.fasta != ''
        GROUP BY c.id, p.id
        """
    ).fetchall()
    compound_rows = connection.execute(
        "SELECT id, smiles FROM compounds WHERE smiles IS NOT NULL AND smiles != ''"
    ).fetchall()
    protein_rows = connection.execute(
        "SELECT id, fasta FROM proteins WHERE fasta IS NOT NULL AND fasta != ''"
    ).fetchall()
    known_pairs = {
        (row["compound_id"], row["protein_id"])
        for row in connection.execute("SELECT compound_id, protein_id FROM activities")
    }
    connection.close()

    positives = [
        (row["compound_id"], row["protein_id"], row["smiles"], row["fasta"], 1)
        for row in positive_rows
    ]
    return positives, compound_rows, protein_rows, known_pairs


def sample_negatives(protein_ids, target_count, compounds, proteins, known_pairs, rng):
    compound_map = {row["id"]: row["smiles"] for row in compounds}
    protein_map = {row["id"]: row["fasta"] for row in proteins if row["id"] in protein_ids}
    compound_ids = list(compound_map)
    protein_ids = list(protein_map)
    negative_pairs = set()
    attempts = 0
    max_attempts = max(target_count * 30, 1000)
    while len(negative_pairs) < target_count and attempts < max_attempts:
        attempts += 1
        compound_id = rng.choice(compound_ids)
        protein_id = rng.choice(protein_ids)
        if (compound_id, protein_id) in known_pairs:
            continue
        negative_pairs.add((compound_id, protein_id))
    if len(negative_pairs) < target_count:
        raise RuntimeError(
            f"Could sample only {len(negative_pairs)} of {target_count} provisional negatives."
        )
    return [
        (compound_id, protein_id, compound_map[compound_id], protein_map[protein_id], 0)
        for compound_id, protein_id in negative_pairs
    ]


def _add_hash_feature(vector, namespace, gram):
    value = namespace.encode("ascii") + b":" + gram.encode("utf-8")
    index = zlib.crc32(value) % FEATURE_COUNT
    vector[index] += 1.0


def featurize(smiles, fasta):
    vector = array("f", [0.0]) * FEATURE_COUNT
    for namespace, sequence in (
        ("s", str(smiles or "")),
        ("p", "".join(str(fasta or "").split()).upper()[:MAX_SEQUENCE_LENGTH]),
    ):
        for size in (3, 4):
            for index in range(max(0, len(sequence) - size + 1)):
                _add_hash_feature(vector, namespace, sequence[index:index + size])
    return torch.tensor(vector)


class LogisticBaseline(nn.Module):
    def __init__(self):
        super().__init__()
        self.linear = nn.Linear(FEATURE_COUNT, 1)

    def forward(self, features):
        return self.linear(features).squeeze(1)


def classification_metrics(truth, probabilities, threshold=0.5):
    positives = sum(truth)
    negatives = len(truth) - positives
    ascending = sorted(zip(probabilities, truth))
    positive_rank_sum = 0.0
    index = 0
    while index < len(ascending):
        end = index + 1
        while end < len(ascending) and ascending[end][0] == ascending[index][0]:
            end += 1
        average_rank = ((index + 1) + end) / 2
        positive_rank_sum += average_rank * sum(label for _, label in ascending[index:end])
        index = end
    auc = (positive_rank_sum - positives * (positives + 1) / 2) / max(
        positives * negatives, 1
    )

    ranked = sorted(zip(probabilities, truth), reverse=True)
    tp = fp = 0
    average_precision = 0.0
    index = 0
    while index < len(ranked):
        end = index + 1
        while end < len(ranked) and ranked[end][0] == ranked[index][0]:
            end += 1
        group_positive = sum(label for _, label in ranked[index:end])
        group_size = end - index
        tp += group_positive
        fp += group_size - group_positive
        average_precision += (group_positive / max(positives, 1)) * (
            tp / max(end, 1)
        )
        index = end

    predicted = [probability >= threshold for probability in probabilities]
    tp = sum(p and y for p, y in zip(predicted, truth))
    fp = sum(p and not y for p, y in zip(predicted, truth))
    fn = sum(not p and y for p, y in zip(predicted, truth))
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    return {
        "threshold": threshold,
        "accuracy": sum(p == bool(y) for p, y in zip(predicted, truth)) / len(truth),
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / max(precision + recall, 1e-12),
        "roc_auc": auc,
        "average_precision": average_precision,
        "brier_score_balanced_sample": sum(
            (probability - label) ** 2 for probability, label in zip(probabilities, truth)
        ) / len(truth),
        "probability_entropy_mean": sum(
            -(p * math.log(max(p, 1e-12)) + (1 - p) * math.log(max(1 - p, 1e-12)))
            for p in probabilities
        ) / len(probabilities),
    }


def main():
    random.seed(RANDOM_SEED)
    torch.manual_seed(RANDOM_SEED)
    rng = random.Random(RANDOM_SEED)
    positives, compounds, proteins, known_pairs = load_data()
    positive_proteins = sorted({row[1] for row in positives})
    rng.shuffle(positive_proteins)
    protein_counts = {}
    for row in positives:
        protein_counts[row[1]] = protein_counts.get(row[1], 0) + 1
    holdout_count = max(1, round(len(positive_proteins) * 0.2))
    holdout_proteins = set(positive_proteins[:holdout_count])
    target_holdout_positives = max(holdout_count, round(len(positives) * 0.2))
    while (
        sum(protein_counts[protein_id] for protein_id in holdout_proteins) < target_holdout_positives
        and len(holdout_proteins) < len(positive_proteins) - 1
    ):
        remaining = [protein_id for protein_id in positive_proteins if protein_id not in holdout_proteins]
        next_protein = max(remaining, key=lambda protein_id: protein_counts[protein_id])
        holdout_proteins.add(next_protein)
    train_proteins = set(positive_proteins) - holdout_proteins

    shuffled_train_proteins = list(train_proteins)
    rng.shuffle(shuffled_train_proteins)
    validation_proteins = set(shuffled_train_proteins[:max(1, round(len(train_proteins) * 0.15))])
    target_validation_positives = max(
        1, round(sum(protein_counts[protein_id] for protein_id in train_proteins) * 0.15)
    )
    while (
        sum(protein_counts[protein_id] for protein_id in validation_proteins) < target_validation_positives
        and len(validation_proteins) < len(train_proteins) - 1
    ):
        remaining = [protein_id for protein_id in train_proteins if protein_id not in validation_proteins]
        next_protein = max(remaining, key=lambda protein_id: protein_counts[protein_id])
        validation_proteins.add(next_protein)
    fit_proteins = train_proteins - validation_proteins

    fit_positives = [row for row in positives if row[1] in fit_proteins]
    validation_positives = [row for row in positives if row[1] in validation_proteins]
    test_positives = [row for row in positives if row[1] in holdout_proteins]
    train_rows = fit_positives + sample_negatives(
        fit_proteins, len(fit_positives), compounds, proteins, known_pairs, rng
    )
    validation_rows = validation_positives + sample_negatives(
        validation_proteins, len(validation_positives), compounds, proteins, known_pairs, rng
    )
    test_rows = test_positives + sample_negatives(
        holdout_proteins, len(test_positives), compounds, proteins, known_pairs, rng
    )
    rng.shuffle(train_rows)
    rng.shuffle(test_rows)

    train_features = torch.stack([featurize(row[2], row[3]) for row in train_rows])
    train_labels = torch.tensor([row[4] for row in train_rows], dtype=torch.float32)
    validation_features = torch.stack([featurize(row[2], row[3]) for row in validation_rows])
    validation_labels = torch.tensor([row[4] for row in validation_rows], dtype=torch.float32)
    test_features = torch.stack([featurize(row[2], row[3]) for row in test_rows])
    test_labels = [row[4] for row in test_rows]

    model = LogisticBaseline()
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.01, weight_decay=1e-4)
    criterion = nn.BCEWithLogitsLoss()
    loader = DataLoader(
        TensorDataset(train_features, train_labels),
        batch_size=256,
        shuffle=True,
    )
    model.train()
    for epoch in range(EPOCHS):
        total_loss = 0.0
        for features, labels in loader:
            optimizer.zero_grad()
            loss = criterion(model(features), labels)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
        print(f"epoch={epoch + 1}/{EPOCHS} loss={total_loss / len(loader):.6f}", flush=True)

    model.eval()
    with torch.no_grad():
        validation_logits = model(validation_features).unsqueeze(1)
        test_logits = model(test_features).unsqueeze(1)

    calibrator = nn.Linear(1, 1)
    calibration_optimizer = torch.optim.LBFGS(calibrator.parameters(), lr=0.1, max_iter=100)
    calibration_loss = nn.BCEWithLogitsLoss()

    def closure():
        calibration_optimizer.zero_grad()
        loss = calibration_loss(calibrator(validation_logits).squeeze(1), validation_labels)
        loss.backward()
        return loss

    calibration_optimizer.step(closure)
    with torch.no_grad():
        validation_probabilities = torch.sigmoid(
            calibrator(validation_logits).squeeze(1)
        ).tolist()
        probabilities = torch.sigmoid(calibrator(test_logits).squeeze(1)).tolist()
    threshold_candidates = sorted({0.0, 0.5, 1.0, *validation_probabilities})
    threshold = max(
        threshold_candidates,
        key=lambda candidate: classification_metrics(
            validation_labels.tolist(), validation_probabilities, candidate
        )["f1"],
    )

    result = {
        "model": "Hashed character n-gram logistic regression",
        "representation": "SMILES and protein FASTA character 2-4 grams",
        "split": "cold-protein holdout",
        "seed": RANDOM_SEED,
        "epochs": EPOCHS,
        "positive_rule": "pChEMBL >= 6",
        "negative_rule": "random unrecorded pairs; not confirmed inactive",
        "training_samples": len(train_rows),
        "validation_samples": len(validation_rows),
        "test_samples": len(test_rows),
        "training_positive_pairs": len(fit_positives),
        "validation_positive_pairs": len(validation_positives),
        "test_positive_pairs": len(test_positives),
        "training_proteins": len(fit_proteins),
        "validation_proteins": len(validation_proteins),
        "held_out_proteins": len(holdout_proteins),
        "dominant_protein_id": max(protein_counts, key=protein_counts.get),
        "dominant_protein_positive_share": max(protein_counts.values()) / len(positives),
        "dominant_protein_in_test": max(protein_counts, key=protein_counts.get) in holdout_proteins,
        "test_positive_by_protein": {
            str(protein_id): protein_counts[protein_id]
            for protein_id in sorted(
                holdout_proteins,
                key=lambda protein_id: protein_counts[protein_id],
                reverse=True,
            )[:10]
        },
        "decision_threshold": threshold,
        "balanced_sampling": True,
        "metrics": classification_metrics(test_labels, probabilities, threshold),
        "limitations": [
            "Unrecorded pairs are not experimentally confirmed negatives.",
            "Balanced-sample probabilities do not estimate real-world interaction prevalence.",
            "Cold-protein results do not replace prospective experimental validation.",
            "Hashed character features are a baseline, not chemistry-aware molecular fingerprints.",
        ],
    }

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "model_state": model.state_dict(),
            "feature_count": FEATURE_COUNT,
            "max_sequence_length": MAX_SEQUENCE_LENGTH,
            "representation": result["representation"],
            "calibrator_state": calibrator.state_dict(),
            "decision_threshold": threshold,
        },
        MODEL_PATH,
    )
    METRICS_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
