"""Encode every target sequence in the dataset with ESM-2.

The classifier's protein side is amino-acid composition plus hashed 3-mers:
statistics of the sequence that say nothing about structure, binding site or
evolutionary relationship. Two unrelated proteins with similar residue
composition look alike to it, which is why the cold-target split lags the other
two by a wide margin.

ESM-2 is a protein language model, so its per-residue states carry
evolutionary and structural signal learned from UniRef. Mean-pooling the last
hidden layer gives one fixed-width vector per target that can replace the
hand-made statistics.

``facebook/esm2_t12_35M_UR50D`` is the 35M-parameter checkpoint, 480 dimensions
wide. It is the largest ESM-2 that embeds a few thousand sequences on CPU in a
reasonable time; the 650M checkpoint is roughly twenty times slower and needs a
GPU to be practical.

The cache is written incrementally and the script resumes, because embedding a
few thousand sequences takes longer than one run usually gets.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
DATASET_PATH = REPO_ROOT / "data" / "processed" / "activity_dataset.csv"
CACHE_PATH = ROOT / "data" / "esm2" / "target_embeddings.npz"
MODEL_NAME = "facebook/esm2_t12_35M_UR50D"
MAX_RESIDUES = 1022  # the checkpoint's position limit, minus its two special tokens


def load_cache(path: Path) -> dict[str, np.ndarray]:
    if not path.is_file():
        return {}
    with np.load(path, allow_pickle=False) as data:
        return {key: data[key] for key in data.files}


def save_cache(path: Path, cache: dict[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp.npz")
    np.savez_compressed(temporary, **cache)
    temporary.replace(path)


def sequence_key(sequence: str) -> str:
    """A stable, filename-safe key for one sequence."""
    import hashlib

    return hashlib.sha256(sequence.encode("ascii", "ignore")).hexdigest()[:32]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--cache", type=Path, default=CACHE_PATH)
    parser.add_argument("--model", default=MODEL_NAME)
    parser.add_argument(
        "--time-budget-seconds",
        type=float,
        default=None,
        help="Stop and save once this much time has passed, so the run can be resumed.",
    )
    parser.add_argument("--batch-size", type=int, default=4)
    args = parser.parse_args()

    if not args.dataset.is_file():
        raise FileNotFoundError(
            f"{args.dataset} is missing. Run scripts/build_activity_dataset.py first."
        )
    sequences = sorted(set(pd.read_csv(args.dataset, usecols=["sequence"])["sequence"]))
    cache = load_cache(args.cache)
    pending = [sequence for sequence in sequences if sequence_key(sequence) not in cache]
    print(
        f"targets={len(sequences)} cached={len(sequences) - len(pending)} pending={len(pending)}",
        flush=True,
    )
    if not pending:
        print("nothing to embed", flush=True)
        return

    import torch
    from transformers import AutoModel, AutoTokenizer

    torch.set_num_threads(min(4, torch.get_num_threads()))
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModel.from_pretrained(args.model)
    model.eval()
    print(f"{args.model}: hidden size {model.config.hidden_size}", flush=True)

    started = time.time()
    done = 0
    # Group by length so a batch is not dominated by padding.
    pending.sort(key=len)
    for index in range(0, len(pending), args.batch_size):
        batch = pending[index:index + args.batch_size]
        encoded = tokenizer(
            [sequence[:MAX_RESIDUES] for sequence in batch],
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=MAX_RESIDUES + 2,
        )
        with torch.no_grad():
            states = model(**encoded).last_hidden_state
        mask = encoded["attention_mask"].unsqueeze(-1).to(states.dtype)
        pooled = (states * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1)
        for sequence, vector in zip(batch, pooled):
            cache[sequence_key(sequence)] = vector.numpy().astype(np.float32)
        done += len(batch)
        if done % 40 < args.batch_size:
            rate = done / max(time.time() - started, 1e-6)
            print(
                f"embedded {done}/{len(pending)} at {rate:.2f} sequences/s, "
                f"{(len(pending) - done) / max(rate, 1e-6) / 60:.1f} min remaining",
                flush=True,
            )
            save_cache(args.cache, cache)
        if args.time_budget_seconds and time.time() - started > args.time_budget_seconds:
            print(f"time budget reached after {done} sequences; saving and stopping", flush=True)
            break

    save_cache(args.cache, cache)
    print(f"cache now holds {len(cache)} embeddings at {args.cache}", flush=True)


if __name__ == "__main__":
    main()
