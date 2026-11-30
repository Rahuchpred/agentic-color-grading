#!/bin/bash
# Double-click to start Grade, then it opens in your browser.
cd "$(dirname "$0")"
PY=python3
( sleep 1.5; open "http://localhost:8765" ) &
exec "$PY" server.py
