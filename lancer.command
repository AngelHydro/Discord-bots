#!/bin/bash
# Lanceur Mac : double-clic. Prépare tout au premier lancement, puis démarre le bot.
cd "$(dirname "$0")" || exit 1
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"

if ! .venv/bin/python -c "" 2>/dev/null; then
  for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10; do
    if "$p" -c "import sys; sys.exit(sys.version_info < (3, 10))" 2>/dev/null; then PY=$p; break; fi
  done
  if [ -z "$PY" ]; then
    echo "Python 3.10 ou plus récent est nécessaire : installe-le depuis https://www.python.org/downloads/ puis relance ce fichier."
    exit 1
  fi
  echo "Première installation…"
  "$PY" -m venv --clear .venv || exit 1
fi
# Réinstalle seulement si requirements.txt a changé
if ! cmp -s requirements.txt .venv/requirements.txt; then
  .venv/bin/python -m pip install -q -r requirements.txt || exit 1
  cp requirements.txt .venv/requirements.txt
fi

if [ ! -f .env ]; then
  cp .env.example .env
  open -e .env
  echo "Remplis le fichier .env qui vient de s'ouvrir (token + mot de passe), enregistre-le, puis relance ce fichier."
  exit 0
fi
exec .venv/bin/python viewer/bot.py
