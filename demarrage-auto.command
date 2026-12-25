#!/bin/bash
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "Lance d'abord lancer.command une fois."
  exit 1
fi
exec .venv/bin/python viewer/autostart.py
