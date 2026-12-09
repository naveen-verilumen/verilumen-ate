# ATE Vector Memory Optimization (React + FastAPI)

Live dashboard for the real test bottleneck:

```text
STIL  --compile-->  Vector memory  --playback-->  DUT pins
```

## Run the live dashboard

```powershell
cd "C:\Users\Mohit\OneDrive\Desktop\vector optimization"
npm run install:all
npm run dev
```

- UI: http://localhost:5173  
- API: http://localhost:8008  

1. Upload a `.stil` file  
2. Click **Run live simulation**  
3. See full-suite vs LSTM vector memory results  

Pattern selection uses **diversity ranking** (farthest-point) on LSTM embeddings.
Without trained weights the LSTM is a **random projection** (warning printed) — still
usable, but not a trained neural compressor. Train optionally:

```powershell
python train_lstm_compressor.py --stil path\to\file.stil --out weights\lstm_compressor.pt
```

Weights are gitignored (`*.pt`). Set `LSTM_WEIGHTS_PATH` to override the default path.

## CLI (optional)

```powershell
python ate_sim.py --keep-ratio 0.6 --period-ns 100
python ate_live_worker.py --stil "C:\Users\Mohit\Downloads\Production_SCAN_stuck_at_1000pat.stil"
```

## Stack

| Piece | Role |
|-------|------|
| `client/` | React + Vite + Recharts live UI |
| `server/` | Python FastAPI upload + SSE (`server/app.py`) |
| `ate_live_worker.py` | Python LSTM / ATE model (JSONL events) |

## Strategies

| Strategy | Meaning |
|----------|---------|
| Full suite | All pattern cycles resident in vector memory |
| LSTM subset | Diversity-selected patterns only (`keep ratio`) |
