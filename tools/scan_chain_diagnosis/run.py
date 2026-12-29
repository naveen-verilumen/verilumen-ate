"""Start the agent on loopback. Override the port with SCDA_PORT."""
import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("api.main:app", host="127.0.0.1", port=int(os.getenv("SCDA_PORT", "8013")))
