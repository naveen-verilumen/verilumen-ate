import os
import sys
from pathlib import Path

import uvicorn

# Add src to Python path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from app import app

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.environ.get("PORT", "8006"))
    print("=" * 60)
    print("  M-BIST SHMOO ML Optimization System (FastAPI)")
    print("  Offline & Local Deployment")
    print(f"  Running at: http://{host}:{port}")
    print("=" * 60)
    uvicorn.run(app, host=host, port=port, log_level="info")
