#!/bin/sh
cd "$(dirname "$0")" || exit 1
if [ -x .venv/bin/python ]; then exec .venv/bin/python start.py; fi
for v in python3.13 python3.12 python3.11 python3; do
  if command -v "$v" >/dev/null 2>&1; then exec "$v" start.py; fi
done
echo "Python 3.11, 3.12 or 3.13 is needed."; exit 1
