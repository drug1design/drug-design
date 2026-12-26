"""RETIRED. Train and evaluate the Dual-GRU model with a cold-protein holdout.

Superseded by train_dti_classifier.py. This model scored ROC AUC 0.477 on its
own holdout, below chance, because its negatives were random unrecorded pairs
rather than measured inactives. Kept as a research record; its checkpoint is no
longer shipped and nothing in the API reads it.

Positive labels are ChEMBL pairs with pChEMBL >= 6. Unrecorded pairs are
sampled as provisional negatives and are not confirmed inactive interactions.
The dominant target is kept in training so the test measures generalization to
other targets; a separate prospectively collected dataset is still required.
"""

from __future__ import annotations

import json
import random
import sqlite3
from pathlib import Path

import torch
from torch import nn
from torch.nn.utils.rnn import pack_padded_sequence
from torch.utils.data import DataLoader, Dataset

from benchmark_dti_models import classification_metrics


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "dti.db"
MODEL_DIR = ROOT / "models"
MODEL_PATH = MODEL_DIR / "dti_deep_model.pt"
METRICS_PATH = MODEL_DIR / "dti_metrics.json"
RANDOM_SEED = 42
MAX_TRAIN_POSITIVES = 1000

random.seed(RANDOM_SEED)
torch.manual_seed(RANDOM_SEED)
torch.set_num_threads(min(4, torch.get_num_threads()))


def protein_sequence(value):
    return "".join(
        line.strip().upper()
        for line in str(value or "").splitlines()
        if line.strip() and not line.startswith(">")
    )


class DtiDataset(Dataset):
    def __init__(self, pairs, smiles_vocabulary, protein_vocabulary, smiles_length=256, protein_length=256):
        self.smiles_vocabulary = smiles_vocabulary
        self.protein_vocabulary = protein_vocabulary
        self.smiles_length = smiles_length
        self.protein_length = protein_length
        self.samples = [
            (
                torch.tensor(
                    self.encode(smiles, smiles_vocabulary, smiles_length),
                    dtype=torch.long,
                ),
                torch.tensor(
                    self.encode(protein_sequence(fasta), protein_vocabulary, protein_length),
                    dtype=torch.long,
                ),
                torch.tensor(label, dtype=torch.float32),
            )
            for smiles, fasta, label in pairs
        ]

    def encode(self, value, vocabulary, length):
        encoded = [vocabulary.get(char, 1) for char in str(value or "")[:length]]
        if len(encoded) < length:
            encoded.extend([0] * (length - len(encoded)))
        return encoded

    def __getitem__(self, index):
        return self.samples[index]

    def __len__(self):
        return len(self.samples)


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


def sample_negatives(protein_ids, target_count, compound_smiles, protein_fasta, known_pairs, rng):
    compound_ids = list(compound_smiles)
    protein_ids = list(protein_ids)
    negatives = set()
    attempts = 0
    max_attempts = max(target_count * 30, 1000)
    while len(negatives) < target_count and attempts < max_attempts:
        attempts += 1
        compound_id = rng.choice(compound_ids)
        protein_id = rng.choice(protein_ids)
        if (compound_id, protein_id) in known_pairs:
            continue
        negatives.add((compound_id, protein_id))
    if len(negatives) < target_count:
        raise RuntimeError(f"Could sample only {len(negatives)} of {target_count} negatives.")
    return [
        (compound_smiles[compound_id], protein_fasta[protein_id], 0)
        for compound_id, protein_id in negatives
    ]


def main():
    rng = random.Random(RANDOM_SEED)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    positive_rows = connection.execute(
        """
        SELECT c.id AS compound_id, p.id AS protein_id, p.chembl_id AS protein_chembl_id,
               c.smiles, p.fasta
        FROM activities a
        JOIN compounds c ON c.id = a.compound_id
        JOIN proteins p ON p.id = a.protein_id
        WHERE a.pchembl_value >= 6
          AND c.smiles IS NOT NULL AND c.smiles != ''
          AND p.fasta IS NOT NULL AND p.fasta != ''
        GROUP BY c.id, p.id
        """
    ).fetchall()
    compounds = connection.execute(
        "SELECT id, smiles FROM compounds WHERE smiles IS NOT NULL AND smiles != ''"
    ).fetchall()
    proteins = connection.execute(
        "SELECT id, fasta FROM proteins WHERE fasta IS NOT NULL AND fasta != ''"
    ).fetchall()
    known_pairs = {
        (row["compound_id"], row["protein_id"])
        for row in connection.execute("SELECT compound_id, protein_id FROM activities")
    }
    connection.close()

    positive_records = [
        (
            row["compound_id"],
            row["protein_id"],
            row["protein_chembl_id"],
            row["smiles"],
            row["fasta"],
            1,
        )
        for row in positive_rows
    ]
    protein_counts = {}
    for row in positive_records:
        protein_counts[row[1]] = protein_counts.get(row[1], 0) + 1
    dominant_protein = max(protein_counts, key=protein_counts.get)
    eligible_proteins = [
        protein_id for protein_id in protein_counts if protein_id != dominant_protein
    ]
    rng.shuffle(eligible_proteins)
    holdout_count = max(1, round(len(eligible_proteins) * 0.2))
    holdout_proteins = set(eligible_proteins[:holdout_count])
    train_proteins = set(protein_counts) - holdout_proteins

    train_positives = [
        (row[3], row[4], row[5])
        for row in positive_records if row[1] in train_proteins
    ]
    test_positives = [
        (row[3], row[4], row[5])
        for row in positive_records if row[1] in holdout_proteins
    ]
    if len(train_positives) > MAX_TRAIN_POSITIVES:
        rng.shuffle(train_positives)
        train_positives = train_positives[:MAX_TRAIN_POSITIVES]
    compound_smiles = {row["id"]: row["smiles"] for row in compounds}
    protein_fasta = {row["id"]: row["fasta"] for row in proteins}
    train_pairs = train_positives + sample_negatives(
        train_proteins, len(train_positives), compound_smiles, protein_fasta, known_pairs, rng
    )
    test_pairs = test_positives + sample_negatives(
        holdout_proteins, len(test_positives), compound_smiles, protein_fasta, known_pairs, rng
    )
    rng.shuffle(train_pairs)
    rng.shuffle(test_pairs)

    smiles_characters = sorted({char for smiles, _, _ in train_pairs for char in smiles})
    protein_characters = sorted({
        char for _, fasta, _ in train_pairs for char in protein_sequence(fasta)
    })
    smiles_vocabulary = {char: index + 2 for index, char in enumerate(smiles_characters)}
    protein_vocabulary = {char: index + 2 for index, char in enumerate(protein_characters)}
    train_dataset = DtiDataset(train_pairs, smiles_vocabulary, protein_vocabulary)
    test_dataset = DtiDataset(test_pairs, smiles_vocabulary, protein_vocabulary)
    print(
        f"training_samples={len(train_dataset)} test_samples={len(test_dataset)} "
        f"protein_length={train_dataset.protein_length}",
        flush=True,
    )
    train_loader = DataLoader(train_dataset, batch_size=128, shuffle=True)
    test_loader = DataLoader(test_dataset, batch_size=128, shuffle=False)

    model = DtiDeepModel(len(smiles_vocabulary) + 2, len(protein_vocabulary) + 2)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
    criterion = nn.BCEWithLogitsLoss()
    epochs = 2
    for epoch in range(epochs):
        model.train()
        total_loss = 0.0
        for smiles, protein, labels in train_loader:
            optimizer.zero_grad()
            loss = criterion(model(smiles, protein), labels)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
        print(f"epoch={epoch + 1}/{epochs} loss={total_loss / len(train_loader):.6f}", flush=True)

    model.eval()
    probabilities = []
    truth = []
    with torch.no_grad():
        for smiles, protein, labels in test_loader:
            probabilities.extend(torch.sigmoid(model(smiles, protein)).tolist())
            truth.extend(labels.to(torch.int64).tolist())

    metrics = {
        "model": "Dual-GRU DTI classifier",
        "inputs": ["SMILES", "protein FASTA"],
        "sequence_handling": "packed sequences; padding excluded from GRU state",
        "split": "cold-protein holdout",
        "dominant_protein_kept_in_training": True,
        "positive_rule": "pChEMBL >= 6",
        "negative_rule": "random unrecorded pairs; not confirmed inactive",
        "samples": len(train_pairs) + len(test_pairs),
        "training_samples": len(train_pairs),
        "test_samples": len(test_pairs),
        "training_positive_pairs": len(train_positives),
        "training_positive_cap": MAX_TRAIN_POSITIVES,
        "test_positive_pairs": len(test_positives),
        "training_proteins": len(train_proteins),
        "held_out_proteins": len(holdout_proteins),
        "epochs": epochs,
        "metrics": classification_metrics(truth, probabilities),
        "limitations": [
            "The dominant EGFR target is in training; the metric measures held-out non-dominant targets.",
            "Unrecorded pairs are not experimentally confirmed negatives.",
            "Balanced-sample probabilities do not estimate real-world interaction prevalence.",
            "The result is not prospective or clinical validation.",
            "Training positives are randomly capped to 1000 for local CPU training.",
        ],
    }

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "model_state": model.state_dict(),
            "smiles_vocabulary": smiles_vocabulary,
            "protein_vocabulary": protein_vocabulary,
            "embedding_size": 64,
            "hidden_size": 128,
            "smiles_length": 256,
            "protein_length": 256,
            "sequence_handling": "packed",
        },
        MODEL_PATH,
    )
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2), flush=True)


if __name__ == "__main__":
    main()
