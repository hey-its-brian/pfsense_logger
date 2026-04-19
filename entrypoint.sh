#!/usr/bin/env bash
set -euo pipefail

# Single process runs the FastAPI app, which owns the syslog listener and
# anomaly scheduler as background tasks. Uvicorn honors WEB_BIND / WEB_PORT.
exec python -m app.main
