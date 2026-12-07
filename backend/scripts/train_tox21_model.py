"""Train exploratory Tox21 assay classifiers from public SMILES data."""

from __future__ import annotations

import csv
import gzip
import json
import random
import zlib
from array import array
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from benchmark_dti_models import classification_metrics


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "admet" / "tox21.csv.gz"
MODEL_DIR = ROOT / "models"
MODEL_PATH = MODEL_DIR / "tox21_model.pt"
METRICS_PATH = MODEL_DIR / "tox21_metrics.json"
RANDOM_SEED = 42
FEATURE_COUNT = 2048
EPOCHS = 12

torch.set_num_threads(min(4, torch.get_num_threads()))


def featurize(smiles):
    features = array("f", [0.0]) * FEATURE_COUNT
    for size in (2, 3, 4):
        for index in range(max(0, len(smiles) - size + 1)):
            gram = ("s:" + smiles[index:index + size]).encode("utf-8")
            features[zlib.crc32(gram) % FEATURE_COUNT] += 1.0
    return torch.tensor(features)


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


def main():
    random.seed(RANDOM_SEED)
    torch.manual_seed(RANDOM_SEED)
    with gzip.open(DATA_PATH, "rt", encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        tasks = [name for name in reader.fieldnames if name not in ("mol_id", "smiles")]
        rows = []
        seen = set()
        for row in reader:
            smiles = (row.get("smiles") or "").strip()
            if not smiles or smiles in seen:
                continue
            seen.add(smiles)
            labels = []
            for task in tasks:
                value = (row.get(task) or "").strip()
                labels.append(float(value) if value in ("0", "1") else float("nan"))
            rows.append((smiles, labels))

    random.shuffle(rows)
    split = max(1, round(len(rows) * 0.8))
    train_rows, test_rows = rows[:split], rows[split:]
    train_features = torch.stack([featurize(smiles) for smiles, _ in train_rows])
    test_features = torch.stack([featurize(smiles) for smiles, _ in test_rows])
    train_labels = torch.tensor([labels for _, labels in train_rows], dtype=torch.float32)
    test_labels = torch.tensor([labels for _, labels in test_rows], dtype=torch.float32)
    train_mask = torch.isfinite(train_labels)
    test_mask = torch.isfinite(test_labels)
    train_labels = torch.nan_to_num(train_labels, nan=0.0)
    model = Tox21Model(FEATURE_COUNT, len(tasks))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001, weight_decay=1e-4)
    loader = DataLoader(
        TensorDataset(train_features, train_labels, train_mask.float()),
        batch_size=256,
        shuffle=True,
    )
    model.train()
    for epoch in range(EPOCHS):
        total_loss = 0.0
        for features, labels, mask in loader:
            optimizer.zero_grad()
            logits = model(features)
            losses = nn.functional.binary_cross_entropy_with_logits(
                logits, labels, reduction="none"
            )
            loss = (losses * mask).sum() / mask.sum().clamp(min=1)
            loss.backward()
            optimizer.step()
            total_loss += loss.item()
        print(f"epoch={epoch + 1}/{EPOCHS} loss={total_loss / len(loader):.6f}", flush=True)

    model.eval()
    with torch.no_grad():
        probabilities = torch.sigmoid(model(test_features))
    task_metrics = {}
    for index, task in enumerate(tasks):
        valid = test_mask[:, index]
        labels = test_labels[valid, index].to(torch.int64).tolist()
        scores = probabilities[valid, index].tolist()
        if len(set(labels)) < 2:
            task_metrics[task] = {"samples": len(labels), "roc_auc": None}
            continue
        task_metrics[task] = {
            "samples": len(labels),
            **classification_metrics(labels, scores),
        }

    measured_auc = [
        metrics["roc_auc"]
        for metrics in task_metrics.values()
        if metrics.get("roc_auc") is not None
    ]
    result = {
        "model": "Tox21 multi-task SMILES character n-gram neural classifier",
        "source": "DeepChem public Tox21 dataset",
        "source_url": "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/tox21.csv.gz",
        "source_license_note": "Verify source dataset licensing and attribution before redistribution.",
        "split": "random split over unique raw SMILES strings",
        "training_samples": len(train_rows),
        "test_samples": len(test_rows),
        "feature_count": FEATURE_COUNT,
        "epochs": EPOCHS,
        "macro_roc_auc": sum(measured_auc) / len(measured_auc) if measured_auc else None,
        "tasks": task_metrics,
        "limitations": [
            "These are twelve specific in-vitro Tox21 assay endpoints, not a complete ADMET profile.",
            "Unlabeled assays are masked; the split is by raw SMILES and may still contain structural analogues across splits.",
            "Scores are exploratory and are not clinical toxicity determinations.",
            "Character n-grams are not chemistry-aware molecular fingerprints.",
        ],
    }

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "model_state": model.state_dict(),
            "feature_count": FEATURE_COUNT,
            "tasks": tasks,
        },
        MODEL_PATH,
    )
    METRICS_PATH.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
