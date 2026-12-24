#!/bin/bash
# Double-click to start the app on a Mac. The first run installs everything.
cd "$(dirname "$0")" || exit 1
PY=python3
[ -x /opt/anaconda3/bin/python3 ] && PY=/opt/anaconda3/bin/python3
if [ ! -x .venv/bin/python ]; then "$PY" -m venv .venv || exit 1; fi
if ! cmp -s requirements.txt .venv/installed.txt; then
  .venv/bin/python -m pip install -r requirements.txt && cp requirements.txt .venv/installed.txt || exit 1
fi
.venv/bin/python -m streamlit run app.py --browser.gatherUsageStats false
