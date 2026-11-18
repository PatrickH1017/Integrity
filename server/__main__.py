"""`python -m server` starts the backend on http://127.0.0.1:8000 (this laptop only)."""
import argparse

import uvicorn

from server.app import create_app

parser = argparse.ArgumentParser(description="Integrity Agent backend (demo prototype)")
parser.add_argument("--port", type=int, default=8000)
args = parser.parse_args()

# Bound to 127.0.0.1 on purpose: there is no reviewer login yet, so nothing else on the network may reach it.
uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="info")
