#!/bin/zsh
# Double-click to start the Node Market and open it in the browser. Close this window to stop it.
cd "$(dirname "$0")"
( sleep 1.5; open "http://localhost:8765/" ) &
python3 server.py
