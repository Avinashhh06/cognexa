#!/usr/bin/env bash
# COGNEXA one-shot setup (macOS/Linux/Git Bash). Run from the project root: bash scripts/setup.sh
set -euo pipefail
[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example"; }
if grep -qE '^JWT_SECRET_KEY=\s*$' .env; then
  SECRET=$(python3 -c "import secrets;print(secrets.token_urlsafe(48))")
  sed -i.bak "s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=${SECRET}|" .env && rm -f .env.bak
  echo "Generated JWT_SECRET_KEY"
fi
echo "Next: add OPENAI_API_KEY / QDRANT_* in .env (see docs/GO_LIVE.md), then run: docker compose up --build"
