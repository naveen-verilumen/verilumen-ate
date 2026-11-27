"""
Minimal LSTM compressor training script (honest path forward).

What this does
--------------
Trains PatternLSTMCompressor with a reconstruction / contrastive-style loss on
streamed STIL scan patterns so embeddings are *not* random weights.

What this does NOT claim
------------------------
- Not a production fault-coverage optimizer.
- Diversity ranking (farthest-point) remains the real pattern selector;
  trained embeddings only improve the geometry of that ranking.

Usage
-----
  python train_lstm_compressor.py --stil path/to/file.stil --epochs 3 --out weights/lstm_compressor.pt

Then inference will auto-load weights/lstm_compressor.pt when present
(see pattern_selector.embed_patterns).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from lstm_compressor import PatternLSTMCompressor
from stil_stream import iter_pattern_scans


def _load_batch(stil: Path, max_patterns: int, device: str):
    ids: list[int] = []
    tensors: list[torch.Tensor] = []
    n_channels: int | None = None
    for ps in iter_pattern_scans(stil, max_patterns=max_patterns):
        arr = ps.data.astype(np.float32)
        # Map {0,1,2} → roughly centered floats
        x = torch.from_numpy((arr - 1.0).astype(np.float32))
        if n_channels is None:
            n_channels = x.shape[1]
        ids.append(ps.pattern_id)
        tensors.append(x)
    if not tensors:
        raise SystemExit(f"No patterns parsed from {stil}")
    return ids, tensors, n_channels or 23


def _synthetic_batch(max_patterns: int, n_channels: int = 23, seq_len: int = 64):
    """Offline bootstrap when no STIL file is present in the repo."""
    ids: list[int] = []
    tensors: list[torch.Tensor] = []
    rng = np.random.default_rng(42)
    for i in range(max_patterns):
        # Ternary-like scan bits in {0,1,2} then centered
        arr = rng.integers(0, 3, size=(seq_len, n_channels), dtype=np.int32)
        x = torch.from_numpy((arr.astype(np.float32) - 1.0))
        ids.append(i + 1)
        tensors.append(x)
    return ids, tensors, n_channels


def train(
    stil: Path | None,
    out: Path,
    epochs: int = 3,
    max_patterns: int = 200,
    hidden_size: int = 64,
    embed_dim: int = 32,
    lr: float = 1e-3,
    device: str = "cpu",
    synthetic: bool = False,
) -> Path:
    if synthetic or stil is None:
        ids, tensors, n_channels = _synthetic_batch(max_patterns)
        stil_label = "synthetic"
    else:
        ids, tensors, n_channels = _load_batch(stil, max_patterns, device)
        stil_label = str(stil)
    model = PatternLSTMCompressor(
        n_channels=n_channels,
        hidden_size=hidden_size,
        embed_dim=embed_dim,
        num_layers=2,
        dropout=0.1,
    ).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    # Lightweight decoder head for reconstruction of mean channel activity
    decoder = nn.Linear(embed_dim, n_channels).to(device)
    opt.add_param_group({"params": decoder.parameters()})

    model.train()
    for epoch in range(epochs):
        total = 0.0
        n = 0
        # Shuffle indices each epoch
        order = np.random.permutation(len(tensors))
        for idx in order:
            x = tensors[int(idx)].unsqueeze(0).to(device)  # (1, T, C)
            emb = model(x)  # (1, E)
            # Target: mean bit activity per channel
            target = x.mean(dim=1)
            pred = decoder(emb)
            # Reconstruction + mild embedding L2 to avoid collapse
            loss = F.mse_loss(pred, target) + 1e-4 * (emb.pow(2).mean())
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += float(loss.item())
            n += 1
        print(f"epoch {epoch + 1}/{epochs}  mean_loss={total / max(n, 1):.6f}  patterns={n}")

    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "state_dict": model.state_dict(),
        "n_channels": n_channels,
        "hidden_size": hidden_size,
        "embed_dim": embed_dim,
        "num_layers": 2,
        "stil": stil_label,
        "pattern_ids_sample": ids[:20],
        "trained": True,
        "synthetic": synthetic or stil is None,
    }
    torch.save(payload, out)
    print(f"Saved trained weights → {out}")
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="Train PatternLSTMCompressor on a STIL file.")
    p.add_argument("--stil", type=Path, default=None, help="Path to .stil scan file")
    p.add_argument(
        "--synthetic",
        action="store_true",
        help="Train on synthetic ternary scan tensors (no STIL required)",
    )
    p.add_argument("--out", type=Path, default=Path("weights/lstm_compressor.pt"))
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--max-patterns", type=int, default=200)
    p.add_argument("--hidden-size", type=int, default=64)
    p.add_argument("--embed-dim", type=int, default=32)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--device", type=str, default="cpu")
    args = p.parse_args()
    if not args.synthetic:
        if args.stil is None:
            raise SystemExit("Provide --stil PATH or pass --synthetic")
        if not args.stil.is_file():
            raise SystemExit(f"STIL not found: {args.stil}")
    train(
        stil=args.stil,
        out=args.out,
        epochs=args.epochs,
        max_patterns=args.max_patterns,
        hidden_size=args.hidden_size,
        embed_dim=args.embed_dim,
        lr=args.lr,
        device=args.device,
        synthetic=args.synthetic,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
